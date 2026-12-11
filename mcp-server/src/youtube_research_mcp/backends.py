"""Data acquisition backends: yt-dlp, youtube-transcript-api, optional YouTube Data API v3, SponsorBlock."""

from __future__ import annotations

import asyncio
import json
import os
import re
from datetime import datetime, timezone
from typing import Any

import httpx

from .models import (
    ChannelAboutMeta,
    RssVideoEntry,
    channel_url,
    normalize_channel_ref,
    parse_about_page_metadata,
    parse_iso_datetime,
    parse_rss_feed,
    parse_search_results_html,
    parse_video_id,
    thumbnail_urls,
    video_url,
    youtube_search_url,
)

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"
SPONSORBLOCK_API = "https://sponsor.ajay.app/api/skipSegments"
_ABOUT_PAGE_HEADERS: dict[str, str] = {
    "Accept-Language": "en-US,en;q=0.9",
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
}


async def _noop_dict() -> dict[str, Any]:
    return {}


async def _noop_none() -> None:
    return None


class _NullLogger:
    """Silences yt-dlp stdout/stderr logging so MCP stdio frames stay clean."""

    def debug(self, msg: str) -> None:
        pass

    def info(self, msg: str) -> None:
        pass

    def warning(self, msg: str) -> None:
        pass

    def error(self, msg: str) -> None:
        pass


def _parse_iso8601_duration(duration: str | None) -> int | None:
    """Parse ISO8601 duration like PT12M34S into total seconds."""
    if not duration:
        return None
    m = re.match(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$", duration)
    if not m:
        return None
    hours = int(m.group(1) or 0)
    minutes = int(m.group(2) or 0)
    seconds = int(m.group(3) or 0)
    return hours * 3600 + minutes * 60 + seconds


def _format_upload_date(upload_date: str | None, timestamp: int | float | None = None) -> str | None:
    if timestamp:
        return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()
    if upload_date and re.match(r"^\d{8}$", str(upload_date)):
        s = str(upload_date)
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}T00:00:00+00:00"
    dt = parse_iso_datetime(upload_date)
    return dt.isoformat() if dt else None


def _build_channel_tab_url(channel_ref: str, tab: str = "videos") -> str:
    kind, val = normalize_channel_ref(channel_ref)
    if kind == "id":
        base = f"https://www.youtube.com/channel/{val}"
    elif kind == "handle":
        base = f"https://www.youtube.com/{val}"
    else:
        base = val.rstrip("/")
        for suffix in ("/videos", "/shorts", "/streams", "/featured", "/about"):
            if base.endswith(suffix):
                base = base[: -len(suffix)]
                break
    return f"{base}/{tab}" if tab else base


def _yt_dlp_extract(url: str, opts: dict[str, Any]) -> dict[str, Any]:
    import yt_dlp

    base_opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "logger": _NullLogger(),
        "skip_download": True,
        "ignoreerrors": True,
        "socket_timeout": 20,
        "retries": 2,
    }
    base_opts.update(opts)
    with yt_dlp.YoutubeDL(base_opts) as ydl:
        info = ydl.extract_info(url, download=False)
    return info or {}


def _parse_json3_subtitles(raw_text: str) -> list[dict[str, Any]]:
    data = json.loads(raw_text)
    events: list[dict[str, Any]] = []
    for ev in data.get("events", []):
        segs = ev.get("segs")
        if not segs:
            continue
        text = "".join(s.get("utf8", "") for s in segs).replace("\n", " ").strip()
        if not text:
            continue
        events.append(
            {
                "startMs": int(ev.get("tStartMs", 0)),
                "durationMs": int(ev.get("dDurationMs", 0)),
                "text": text,
            }
        )
    return events


def _parse_vtt_subtitles(raw_text: str) -> list[dict[str, Any]]:
    """Minimal WebVTT parser returning timed events."""
    events: list[dict[str, Any]] = []
    blocks = re.split(r"\r?\n\r?\n", raw_text)
    ts_re = re.compile(
        r"(?:(\d{2}):)?(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*(?:(\d{2}):)?(\d{2}):(\d{2})[.,](\d{3})"
    )

    def to_ms(h: str | None, m: str, s: str, ms: str) -> int:
        return ((int(h or 0) * 3600) + (int(m) * 60) + int(s)) * 1000 + int(ms)

    prev_text = ""
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        match = None
        text_start = 0
        for idx, ln in enumerate(lines):
            m = ts_re.search(ln)
            if m:
                match = m
                text_start = idx + 1
                break
        if not match:
            continue
        start_ms = to_ms(match.group(1), match.group(2), match.group(3), match.group(4))
        end_ms = to_ms(match.group(5), match.group(6), match.group(7), match.group(8))
        raw_caption = " ".join(lines[text_start:])
        cleaned = re.sub(r"<[^>]+>", "", raw_caption).strip()
        if not cleaned or cleaned == prev_text:
            continue
        prev_text = cleaned
        events.append(
            {
                "startMs": start_ms,
                "durationMs": max(0, end_ms - start_ms),
                "text": cleaned,
            }
        )
    return events


class YouTubeBackend:
    """Unified async YouTube data backend (yt-dlp + optional YouTube Data API v3 + SponsorBlock)."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        max_concurrency: int = 3,
        http_timeout: float = 20.0,
    ) -> None:
        self.api_key = api_key if api_key is not None else os.environ.get("YOUTUBE_API_KEY")
        self._sem = asyncio.Semaphore(max_concurrency)
        self._http_timeout = http_timeout
        self._http_client: httpx.AsyncClient | None = None

    def _get_http_client(self) -> httpx.AsyncClient:
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient(
                timeout=self._http_timeout,
                follow_redirects=True,
                limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
            )
        return self._http_client

    async def aclose(self) -> None:
        if self._http_client is not None and not self._http_client.is_closed:
            await self._http_client.aclose()
            self._http_client = None

    def status(self) -> dict[str, Any]:
        try:
            import yt_dlp

            ytdlp_ver = yt_dlp.version.__version__
        except Exception:
            ytdlp_ver = "unavailable"
        return {
            "ytDlpVersion": ytdlp_ver,
            "youtubeDataApiConfigured": bool(self.api_key),
            "sponsorBlockEnabled": True,
            "mode": "youtube_data_api_plus_yt_dlp" if self.api_key else "yt_dlp_local_zero_key",
        }

    async def fetch_sponsorblock(self, video_id: str) -> list[dict[str, Any]]:
        """Query SponsorBlock public API for sponsor/selfpromo segments (best-effort)."""
        vid = parse_video_id(video_id)
        try:
            client = self._get_http_client()
            resp = await client.get(
                SPONSORBLOCK_API,
                params={
                    "videoID": vid,
                    "categories": json.dumps(["sponsor", "selfpromo"]),
                },
                timeout=8.0,
            )
            if resp.status_code != 200:
                return []
            payload = resp.json()
            segments: list[dict[str, Any]] = []
            for seg in payload if isinstance(payload, list) else []:
                pair = seg.get("segment") or []
                if len(pair) == 2:
                    segments.append(
                        {
                            "category": seg.get("category"),
                            "startSeconds": round(float(pair[0]), 1),
                            "endSeconds": round(float(pair[1]), 1),
                            "momentUrl": video_url(vid, int(float(pair[0]))),
                        }
                    )
            return segments
        except Exception:
            return []

    async def fetch_video(self, video_id_or_url: str, *, include_sponsorblock: bool = True) -> dict[str, Any]:
        """Fetch full metadata for a single video."""
        vid = parse_video_id(video_id_or_url)
        sb_task = asyncio.create_task(self.fetch_sponsorblock(vid)) if include_sponsorblock else None

        video_data: dict[str, Any] | None = None
        if self.api_key:
            video_data = await self._api_fetch_video(vid)

        if video_data is None:
            async with self._sem:
                info = await asyncio.to_thread(
                    _yt_dlp_extract,
                    video_url(vid),
                    {"extract_flat": False},
                )
            if not info or not info.get("id"):
                raise RuntimeError(f"Video {vid} could not be fetched (may be private, deleted, or unavailable).")
            handle = info.get("uploader_id")
            if handle and not str(handle).startswith("@"):
                handle = f"@{handle}"
            duration = info.get("duration")
            video_data = {
                "id": vid,
                "title": info.get("title"),
                "description": info.get("description") or "",
                "tags": info.get("tags") or [],
                "categories": info.get("categories") or [],
                "channelId": info.get("channel_id"),
                "channelTitle": info.get("channel") or info.get("uploader"),
                "channelHandle": handle,
                "channelSubscribers": info.get("channel_follower_count"),
                "channelUrl": channel_url(info.get("channel_id"), handle),
                "publishedAt": _format_upload_date(info.get("upload_date"), info.get("timestamp")),
                "durationSeconds": int(duration) if duration is not None else None,
                "viewCount": info.get("view_count"),
                "likeCount": info.get("like_count"),
                "commentCount": info.get("comment_count"),
                "defaultAudioLanguage": info.get("language"),
                "isShort": bool(duration is not None and duration <= 60),
                "isLive": bool(info.get("is_live") or info.get("was_live")),
                "url": video_url(vid),
                "thumbnails": thumbnail_urls(vid),
            }

        if sb_task is not None:
            video_data["sponsorBlockSegments"] = await sb_task
        else:
            video_data["sponsorBlockSegments"] = []
        return video_data

    async def _api_fetch_video(self, vid: str) -> dict[str, Any] | None:
        try:
            client = self._get_http_client()
            resp = await client.get(
                f"{YOUTUBE_API_BASE}/videos",
                params={
                    "part": "snippet,statistics,contentDetails",
                    "id": vid,
                    "key": self.api_key,
                },
            )
            if resp.status_code != 200:
                return None
            items = resp.json().get("items") or []
            if not items:
                return None
            item = items[0]
            sn = item.get("snippet") or {}
            st = item.get("statistics") or {}
            cd = item.get("contentDetails") or {}
            dur = _parse_iso8601_duration(cd.get("duration"))
            return {
                "id": vid,
                "title": sn.get("title"),
                "description": sn.get("description") or "",
                "tags": sn.get("tags") or [],
                "categories": [sn.get("categoryId")] if sn.get("categoryId") else [],
                "channelId": sn.get("channelId"),
                "channelTitle": sn.get("channelTitle"),
                "channelHandle": None,
                "channelSubscribers": None,
                "channelUrl": channel_url(sn.get("channelId")),
                "publishedAt": sn.get("publishedAt"),
                "durationSeconds": dur,
                "viewCount": int(st["viewCount"]) if "viewCount" in st else None,
                "likeCount": int(st["likeCount"]) if "likeCount" in st else None,
                "commentCount": int(st["commentCount"]) if "commentCount" in st else None,
                "defaultAudioLanguage": sn.get("defaultAudioLanguage") or sn.get("defaultLanguage"),
                "isShort": bool(dur is not None and dur <= 60),
                "isLive": sn.get("liveBroadcastContent") in {"live", "upcoming"},
                "url": video_url(vid),
                "thumbnails": thumbnail_urls(vid),
            }
        except Exception:
            return None

    async def fetch_channel_with_videos(
        self,
        channel_ref: str,
        *,
        tab: str = "videos",
        max_videos: int = 60,
    ) -> dict[str, Any]:
        """Fetch a channel's profile and its recent videos or shorts tab."""
        tab_url = _build_channel_tab_url(channel_ref, tab=tab)
        async with self._sem:
            info = await asyncio.to_thread(
                _yt_dlp_extract,
                tab_url,
                {
                    "extract_flat": "in_playlist",
                    "playlistend": max_videos,
                },
            )
        if not info:
            raise RuntimeError(f"Could not load channel {channel_ref!r} ({tab} tab).")

        cid = info.get("channel_id") or info.get("id")
        handle = info.get("uploader_id")
        if handle and not str(handle).startswith("@"):
            handle = f"@{handle}"
        # Prefer handle from input if yt-dlp didn't return one
        kind, norm_val = normalize_channel_ref(channel_ref)
        if not handle and kind == "handle":
            handle = norm_val

        avatar_url = None
        thumbs = info.get("thumbnails") or []
        if thumbs:
            # Prefer square avatar thumbnail if available
            avatars = [t for t in thumbs if t.get("url") and "yt3.googleusercontent.com" in str(t.get("url"))]
            avatar_url = (avatars[-1]["url"] if avatars else thumbs[-1].get("url"))

        raw_entries = info.get("entries") or []
        videos: list[dict[str, Any]] = []
        for entry in raw_entries:
            if not entry or not entry.get("id"):
                continue
            vid = str(entry["id"])
            if len(vid) != 11:
                continue
            dur = entry.get("duration")
            is_short = (tab == "shorts") or bool(dur is not None and dur <= 60)
            videos.append(
                {
                    "id": vid,
                    "title": entry.get("title"),
                    "description": entry.get("description") or "",
                    "channelId": cid,
                    "channelTitle": info.get("channel") or info.get("uploader") or info.get("title"),
                    "channelHandle": handle,
                    "publishedAt": _format_upload_date(entry.get("upload_date"), entry.get("timestamp")),
                    "durationSeconds": int(dur) if dur is not None else None,
                    "viewCount": entry.get("view_count"),
                    "likeCount": entry.get("like_count"),
                    "commentCount": entry.get("comment_count"),
                    "isShort": is_short,
                    "url": video_url(vid),
                    "thumbnails": thumbnail_urls(vid),
                }
            )

        profile = {
            "channelId": cid,
            "handle": handle,
            "title": info.get("channel") or info.get("uploader") or info.get("title"),
            "description": info.get("description") or "",
            "avatarUrl": avatar_url,
            "subscribers": info.get("channel_follower_count"),
            "totalViews": None,
            "videoCount": info.get("playlist_count") or len(videos),
            "joinedDate": None,
            "country": None,
            "url": channel_url(cid, handle),
            "tags": info.get("tags") or [],
        }

        # Concurrently enrich via YouTube RSS (publish dates + exact view counts for latest 15 uploads)
        # and public /about page (or YouTube Data API v3 if configured) for channel-level stats.
        if cid and cid.startswith("UC"):
            need_rss = any(
                v.get("publishedAt") is None or v.get("viewCount") is None for v in videos
            )
            rss_coro = self._fetch_rss_entries(cid) if need_rss else _noop_dict()
            about_coro = (
                self._fetch_channel_about_meta(cid)
                if not self.api_key
                else _noop_dict()
            )
            api_coro = self._api_fetch_channel_meta(cid) if self.api_key else _noop_none()

            rss_entries, about_meta, api_meta = await asyncio.gather(
                rss_coro, about_coro, api_coro
            )

            # Fallback to /about if API key was set but API call failed
            if self.api_key and not api_meta:
                about_meta = await self._fetch_channel_about_meta(cid)

            if about_meta:
                for k in ("videoCount", "totalViews", "joinedDate", "country"):
                    val = about_meta.get(k)
                    if val is not None:
                        profile[k] = val
                if profile.get("subscribers") is None and about_meta.get("subscribers") is not None:
                    profile["subscribers"] = about_meta["subscribers"]

            if api_meta:
                for k, v in api_meta.items():
                    if v is not None:
                        profile[k] = v

            if rss_entries:
                for v in videos:
                    rss_entry = rss_entries.get(v["id"])
                    if not rss_entry:
                        continue
                    if not v.get("publishedAt") and rss_entry.get("publishedAt"):
                        v["publishedAt"] = rss_entry["publishedAt"]
                    if v.get("viewCount") is None and rss_entry.get("viewCount") is not None:
                        v["viewCount"] = rss_entry["viewCount"]

        # For Shorts tab, if zero Shorts have viewCount after RSS enrichment (e.g. channel hasn't
        # posted a Short in its latest 15 uploads), concurrently hydrate up to 5 Shorts so
        # shortsStats still computes real metrics.
        if tab == "shorts" and videos and all(v.get("viewCount") is None for v in videos):
            sample = videos[:5]
            hydrated = await asyncio.gather(
                *(self._safe_fetch_video(v["id"], include_sponsorblock=False) for v in sample)
            )
            for v, det in zip(sample, hydrated):
                if not det:
                    continue
                if det.get("viewCount") is not None:
                    v["viewCount"] = det["viewCount"]
                if not v.get("publishedAt") and det.get("publishedAt"):
                    v["publishedAt"] = det["publishedAt"]
                if v.get("durationSeconds") is None and det.get("durationSeconds") is not None:
                    v["durationSeconds"] = det["durationSeconds"]
                if v.get("likeCount") is None and det.get("likeCount") is not None:
                    v["likeCount"] = det["likeCount"]
                if v.get("commentCount") is None and det.get("commentCount") is not None:
                    v["commentCount"] = det["commentCount"]
                if profile.get("subscribers") is None and det.get("channelSubscribers") is not None:
                    profile["subscribers"] = det["channelSubscribers"]

        return {"channel": profile, "videos": videos}

    async def _safe_fetch_video(
        self, vid: str, *, include_sponsorblock: bool = False
    ) -> dict[str, Any] | None:
        try:
            return await self.fetch_video(vid, include_sponsorblock=include_sponsorblock)
        except Exception:
            return None

    async def _api_fetch_channel_meta(self, channel_id: str) -> dict[str, Any] | None:
        try:
            client = self._get_http_client()
            resp = await client.get(
                f"{YOUTUBE_API_BASE}/channels",
                params={
                    "part": "snippet,statistics",
                    "id": channel_id,
                    "key": self.api_key,
                },
            )
            if resp.status_code != 200:
                return None
            items = resp.json().get("items") or []
            if not items:
                return None
            item = items[0]
            sn = item.get("snippet") or {}
            st = item.get("statistics") or {}
            custom_url = sn.get("customUrl")
            handle = custom_url if (custom_url and custom_url.startswith("@")) else None
            thumbs = sn.get("thumbnails") or {}
            avatar = (thumbs.get("high") or thumbs.get("medium") or thumbs.get("default") or {}).get("url")
            return {
                "title": sn.get("title"),
                "description": sn.get("description"),
                "handle": handle,
                "avatarUrl": avatar,
                "joinedDate": sn.get("publishedAt"),
                "country": sn.get("country"),
                "subscribers": int(st["subscriberCount"]) if "subscriberCount" in st else None,
                "totalViews": int(st["viewCount"]) if "viewCount" in st else None,
                "videoCount": int(st["videoCount"]) if "videoCount" in st else None,
            }
        except Exception:
            return None

    async def _fetch_channel_about_meta(self, channel_id: str) -> ChannelAboutMeta:
        """Fetch YouTube's public /about page and parse channel stats and metadata."""
        try:
            client = self._get_http_client()
            resp = await client.get(
                f"https://www.youtube.com/channel/{channel_id}/about",
                headers=_ABOUT_PAGE_HEADERS,
                timeout=10.0,
            )
            if resp.status_code != 200:
                return {}
            return parse_about_page_metadata(resp.text)
        except Exception:
            return {}

    async def _fetch_rss_entries(self, channel_id: str) -> dict[str, RssVideoEntry]:
        """Read YouTube's public Atom feed for exact publish timestamps and view counts (latest 15 uploads)."""
        try:
            client = self._get_http_client()
            resp = await client.get(
                f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}",
                timeout=10.0,
            )
            if resp.status_code != 200:
                return {}
            return parse_rss_feed(resp.text)
        except Exception:
            return {}

    async def fetch_transcript(
        self,
        video_id_or_url: str,
        *,
        languages: list[str] | None = None,
        max_seconds: int | None = None,
    ) -> dict[str, Any]:
        """Fetch video transcript with timed events[] via youtube-transcript-api, fallback yt-dlp."""
        vid = parse_video_id(video_id_or_url)
        langs = languages or ["en", "en-US", "en-GB"]

        events: list[dict[str, Any]] = []
        used_lang: str | None = None
        is_generated: bool | None = None

        # Path 1: youtube-transcript-api
        try:
            events, used_lang, is_generated = await asyncio.to_thread(
                self._fetch_transcript_yta, vid, langs
            )
        except Exception:
            events = []

        # Path 2: yt-dlp subtitle extraction fallback
        if not events:
            events, used_lang, is_generated = await self._fetch_transcript_ytdlp(vid, langs)

        if max_seconds is not None and max_seconds > 0:
            cutoff_ms = int(max_seconds * 1000)
            events = [ev for ev in events if ev["startMs"] <= cutoff_ms]

        full_text = " ".join(ev["text"] for ev in events).strip()
        return {
            "videoId": vid,
            "url": video_url(vid),
            "available": bool(events),
            "language": used_lang,
            "isGenerated": is_generated,
            "truncatedToSeconds": max_seconds,
            "eventCount": len(events),
            "fullText": full_text,
            "events": events,
        }

    @staticmethod
    def _fetch_transcript_yta(
        vid: str, langs: list[str]
    ) -> tuple[list[dict[str, Any]], str | None, bool | None]:
        from youtube_transcript_api import YouTubeTranscriptApi

        # Support both youtube-transcript-api >= 1.0 (instance API) and 0.6.x (classmethod API)
        if hasattr(YouTubeTranscriptApi, "list_transcripts"):
            transcript_list = YouTubeTranscriptApi.list_transcripts(vid)
            try:
                transcript = transcript_list.find_transcript(langs)
            except Exception:
                transcript = next(iter(transcript_list))
            raw = transcript.fetch()
            lang = getattr(transcript, "language_code", None)
            is_gen = getattr(transcript, "is_generated", None)
        else:
            api = YouTubeTranscriptApi()
            transcript_list = api.list(vid)
            try:
                transcript = transcript_list.find_transcript(langs)
            except Exception:
                transcript = next(iter(transcript_list))
            fetched = transcript.fetch()
            raw = fetched.to_raw_data() if hasattr(fetched, "to_raw_data") else list(fetched)
            lang = getattr(transcript, "language_code", None)
            is_gen = getattr(transcript, "is_generated", None)

        events: list[dict[str, Any]] = []
        for row in raw:
            text = (row.get("text") if isinstance(row, dict) else getattr(row, "text", "")) or ""
            start = row.get("start") if isinstance(row, dict) else getattr(row, "start", 0.0)
            dur = row.get("duration") if isinstance(row, dict) else getattr(row, "duration", 0.0)
            cleaned = text.replace("\n", " ").strip()
            if cleaned:
                events.append(
                    {
                        "startMs": int(round(float(start) * 1000)),
                        "durationMs": int(round(float(dur) * 1000)),
                        "text": cleaned,
                    }
                )
        return events, lang, is_gen

    async def _fetch_transcript_ytdlp(
        self, vid: str, langs: list[str]
    ) -> tuple[list[dict[str, Any]], str | None, bool | None]:
        async with self._sem:
            info = await asyncio.to_thread(
                _yt_dlp_extract,
                video_url(vid),
                {"writesubtitles": True, "writeautomaticsub": True},
            )
        subs = info.get("subtitles") or {}
        auto_subs = info.get("automatic_captions") or {}

        chosen_track = None
        used_lang = None
        is_gen = False
        for source, gen_flag in ((subs, False), (auto_subs, True)):
            for lang in langs:
                if lang in source and source[lang]:
                    chosen_track = source[lang]
                    used_lang = lang
                    is_gen = gen_flag
                    break
            if chosen_track:
                break
        if not chosen_track:
            for source, gen_flag in ((subs, False), (auto_subs, True)):
                if source:
                    used_lang = next(iter(source.keys()))
                    chosen_track = source[used_lang]
                    is_gen = gen_flag
                    break
        if not chosen_track:
            return [], None, None

        # Prefer json3, then vtt
        track_url = None
        track_ext = None
        for preferred_ext in ("json3", "vtt"):
            for fmt in chosen_track:
                if fmt.get("ext") == preferred_ext and fmt.get("url"):
                    track_url = fmt["url"]
                    track_ext = preferred_ext
                    break
            if track_url:
                break
        if not track_url:
            return [], used_lang, is_gen

        client = self._get_http_client()
        resp = await client.get(track_url)
        if resp.status_code != 200:
            return [], used_lang, is_gen

        if track_ext == "json3":
            return _parse_json3_subtitles(resp.text), used_lang, is_gen
        return _parse_vtt_subtitles(resp.text), used_lang, is_gen

    async def fetch_comments(
        self,
        video_id_or_url: str,
        *,
        max_comments: int = 100,
        sort: str = "top",
    ) -> dict[str, Any]:
        """Fetch top or newest comments for a video, deduped and with accurate owner flag."""
        vid = parse_video_id(video_id_or_url)
        if self.api_key:
            api_res = await self._api_fetch_comments(vid, max_comments=max_comments, sort=sort)
            if api_res is not None:
                return api_res

        async with self._sem:
            info = await asyncio.to_thread(
                _yt_dlp_extract,
                video_url(vid),
                {
                    "getcomments": True,
                    "extractor_args": {
                        "youtube": {
                            "max_comments": [str(max_comments), "all", "0", "0"],
                            "comment_sort": ["top" if sort == "top" else "new"],
                        }
                    },
                },
            )
        if not info:
            return {
                "videoId": vid,
                "url": video_url(vid),
                "commentsDisabled": True,
                "count": 0,
                "comments": [],
            }

        channel_id = info.get("channel_id")
        raw_comments = info.get("comments") or []
        seen: set[tuple[str, str]] = set()
        comments: list[dict[str, Any]] = []
        for c in raw_comments:
            author = str(c.get("author") or "").strip()
            text = str(c.get("text") or "").strip()
            if not text:
                continue
            key = (author.lower(), text)
            if key in seen:
                continue
            seen.add(key)
            author_cid = c.get("author_id")
            is_owner = bool(c.get("author_is_uploader") or (channel_id and author_cid == channel_id))
            comments.append(
                {
                    "id": c.get("id"),
                    "author": author,
                    "authorChannelId": author_cid,
                    "authorIsChannelOwner": is_owner,
                    "text": text,
                    "likeCount": c.get("like_count"),
                    "publishedAt": _format_upload_date(None, c.get("timestamp")),
                    "timeText": c.get("_time_text"),
                    "isPinned": bool(c.get("is_pinned")),
                }
            )
            if len(comments) >= max_comments:
                break

        return {
            "videoId": vid,
            "url": video_url(vid),
            "commentsDisabled": len(comments) == 0 and info.get("comment_count") in (None, 0),
            "count": len(comments),
            "comments": comments,
        }

    async def _api_fetch_comments(
        self, vid: str, *, max_comments: int, sort: str
    ) -> dict[str, Any] | None:
        try:
            order = "relevance" if sort == "top" else "time"
            comments: list[dict[str, Any]] = []
            seen: set[tuple[str, str]] = set()
            page_token: str | None = None
            client = self._get_http_client()
            while len(comments) < max_comments:
                params: dict[str, Any] = {
                    "part": "snippet",
                    "videoId": vid,
                    "maxResults": min(100, max_comments - len(comments)),
                    "order": order,
                    "textFormat": "plainText",
                    "key": self.api_key,
                }
                if page_token:
                    params["pageToken"] = page_token
                resp = await client.get(f"{YOUTUBE_API_BASE}/commentThreads", params=params)
                if resp.status_code == 403 and "commentsDisabled" in resp.text:
                    return {
                        "videoId": vid,
                        "url": video_url(vid),
                        "commentsDisabled": True,
                        "count": 0,
                        "comments": [],
                    }
                if resp.status_code != 200:
                    return None
                data = resp.json()
                for item in data.get("items") or []:
                    sn = (item.get("snippet") or {}).get("topLevelComment", {}).get("snippet") or {}
                    channel_id = (item.get("snippet") or {}).get("channelId")
                    author = str(sn.get("authorDisplayName") or "").strip()
                    text = str(sn.get("textDisplay") or "").strip()
                    key = (author.lower(), text)
                    if not text or key in seen:
                        continue
                    seen.add(key)
                    author_cid = (sn.get("authorChannelId") or {}).get("value")
                    comments.append(
                        {
                            "id": item.get("id"),
                            "author": author,
                            "authorChannelId": author_cid,
                            "authorIsChannelOwner": bool(channel_id and author_cid == channel_id),
                            "text": text,
                            "likeCount": sn.get("likeCount"),
                            "publishedAt": sn.get("publishedAt"),
                            "timeText": None,
                            "isPinned": False,
                        }
                    )
                page_token = data.get("nextPageToken")
                if not page_token:
                    break
            return {
                "videoId": vid,
                "url": video_url(vid),
                "commentsDisabled": False,
                "count": len(comments),
                "comments": comments,
            }
        except Exception:
            return None

    async def search_videos_raw(
        self,
        query: str,
        *,
        limit: int = 30,
        published_after: datetime | None = None,
        recency: str | None = None,
        sort: str = "relevance",
        language: str | None = None,
    ) -> list[dict[str, Any]]:
        """Search YouTube videos via YouTube Data API v3 (if key set) or yt-dlp ytsearch."""
        if self.api_key:
            api_hits = await self._api_search_videos(
                query, limit=limit, published_after=published_after, sort=sort, language=language
            )
            if api_hits:
                return api_hits

        filtered_url = youtube_search_url(query, recency=recency, sort=sort)
        if filtered_url:
            target = filtered_url
            opts: dict[str, Any] = {"extract_flat": "in_playlist", "playlistend": limit}
        else:
            search_prefix = f"ytsearchdate{limit}" if sort == "date" else f"ytsearch{limit}"
            target = f"{search_prefix}:{query}"
            opts = {"extract_flat": "in_playlist"}

        async def _run_search(search_target: str, search_opts: dict[str, Any]) -> list[dict[str, Any]]:
            async with self._sem:
                info = await asyncio.to_thread(_yt_dlp_extract, search_target, search_opts)
            return list(info.get("entries") or [])

        entries = await _run_search(target, opts)
        if not entries:
            await asyncio.sleep(0.5)
            entries = await _run_search(target, opts)
        if not entries:
            html_hits = await self._fetch_search_results_html(
                query, recency=recency, limit=limit
            )
            if html_hits:
                return html_hits
            if filtered_url:
                entries = await _run_search(
                    f"ytsearch{limit}:{query}", {"extract_flat": "in_playlist"}
                )
        hits: list[dict[str, Any]] = []
        for entry in entries:
            if not entry or not entry.get("id"):
                continue
            vid = str(entry["id"])
            if len(vid) != 11:
                continue
            dur = entry.get("duration")
            handle = entry.get("uploader_id")
            if handle and not str(handle).startswith("@"):
                handle = f"@{handle}"
            hits.append(
                {
                    "id": vid,
                    "title": entry.get("title"),
                    "description": entry.get("description") or "",
                    "channelId": entry.get("channel_id"),
                    "channelTitle": entry.get("channel") or entry.get("uploader"),
                    "channelHandle": handle,
                    "publishedAt": _format_upload_date(entry.get("upload_date"), entry.get("timestamp")),
                    "durationSeconds": int(dur) if dur is not None else None,
                    "viewCount": entry.get("view_count"),
                    "isShort": bool(dur is not None and dur <= 60),
                    "url": video_url(vid),
                    "thumbnails": thumbnail_urls(vid),
                }
            )
        return hits

    async def _fetch_search_results_html(
        self,
        query: str,
        *,
        recency: str | None = None,
        limit: int = 30,
    ) -> list[dict[str, Any]]:
        """Direct HTML /results fallback independent of yt-dlp's /youtubei/v1/search endpoint."""
        from urllib.parse import quote_plus

        url = youtube_search_url(query, recency=recency) or (
            f"https://www.youtube.com/results?search_query={quote_plus(query.strip())}"
        )
        try:
            client = self._get_http_client()
            resp = await client.get(url, headers=YOUTUBE_HTML_HEADERS)
            if resp.status_code != 200:
                return []
            return parse_search_results_html(resp.text, limit=limit)
        except Exception:
            return []

    async def _api_search_videos(
        self,
        query: str,
        *,
        limit: int,
        published_after: datetime | None,
        sort: str,
        language: str | None,
    ) -> list[dict[str, Any]]:
        try:
            order_map = {"relevance": "relevance", "views": "viewCount", "date": "date"}
            params: dict[str, Any] = {
                "part": "snippet",
                "type": "video",
                "q": query,
                "maxResults": min(50, limit),
                "order": order_map.get(sort, "relevance"),
                "key": self.api_key,
            }
            if published_after:
                params["publishedAfter"] = published_after.strftime("%Y-%m-%dT%H:%M:%SZ")
            if language:
                params["relevanceLanguage"] = language

            client = self._get_http_client()
            resp = await client.get(f"{YOUTUBE_API_BASE}/search", params=params)
            if resp.status_code != 200:
                return []
            items = resp.json().get("items") or []
            vids = [
                it["id"]["videoId"]
                for it in items
                if isinstance(it.get("id"), dict) and it["id"].get("videoId")
            ]
            if not vids:
                return []
            # Batch hydrate statistics & duration in 1 unit
            vresp = await client.get(
                f"{YOUTUBE_API_BASE}/videos",
                params={
                    "part": "snippet,statistics,contentDetails",
                    "id": ",".join(vids),
                    "key": self.api_key,
                },
            )
            if vresp.status_code != 200:
                return []
            hits: list[dict[str, Any]] = []
            for item in vresp.json().get("items") or []:
                vid = item["id"]
                sn = item.get("snippet") or {}
                st = item.get("statistics") or {}
                cd = item.get("contentDetails") or {}
                dur = _parse_iso8601_duration(cd.get("duration"))
                hits.append(
                    {
                        "id": vid,
                        "title": sn.get("title"),
                        "description": sn.get("description") or "",
                        "tags": sn.get("tags") or [],
                        "channelId": sn.get("channelId"),
                        "channelTitle": sn.get("channelTitle"),
                        "channelHandle": None,
                        "publishedAt": sn.get("publishedAt"),
                        "durationSeconds": dur,
                        "viewCount": int(st["viewCount"]) if "viewCount" in st else None,
                        "likeCount": int(st["likeCount"]) if "likeCount" in st else None,
                        "commentCount": int(st["commentCount"]) if "commentCount" in st else None,
                        "defaultAudioLanguage": sn.get("defaultAudioLanguage"),
                        "isShort": bool(dur is not None and dur <= 60),
                        "url": video_url(vid),
                        "thumbnails": thumbnail_urls(vid),
                    }
                )
            return hits
        except Exception:
            return []
