"""Identifier normalization, recency token parsing, and shared utilities."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, TypedDict
from urllib.parse import parse_qs, quote_plus, urlparse

VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{20,26}$")
HANDLE_RE = re.compile(r"^@[A-Za-z0-9._-]{2,60}$")

_YOUTUBE_HOSTS: frozenset[str] = frozenset(
    {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
)
_YOUTUBE_VIDEO_HOSTS: frozenset[str] = _YOUTUBE_HOSTS | frozenset(
    {"youtube-nocookie.com", "www.youtube-nocookie.com"}
)
_YOUTU_BE_HOSTS: frozenset[str] = frozenset({"youtu.be", "www.youtu.be"})
_CHANNEL_PATH_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._@-]{1,100}$")

RECENCY_DAYS: dict[str, int] = {
    "week": 7,
    "month": 30,
    "trimester": 90,
    "semester": 180,
    "year": 365,
}

_YOUTUBE_SEARCH_RECENCY_SP: dict[str, str] = {
    "week": "EgIIAw%3D%3D",
    "month": "EgIIBA%3D%3D",
    "trimester": "EgIIBQ%3D%3D",
    "semester": "EgIIBQ%3D%3D",
    "year": "EgIIBQ%3D%3D",
}

DEFAULT_EXCLUDE_TERMS: tuple[str, ...] = (
    "music",
    "song",
    "lofi",
    "movies",
    "trailer",
    "compilation",
    "kids",
    "nursery",
    "news",
    "politics",
    "lingerie",
    "haul",
    "asmr",
    "reaction",
    "live stream",
)


def parse_video_id(raw: str) -> str:
    """Extract a bare 11-character YouTube video ID from an ID or URL."""
    value = raw.strip()
    if VIDEO_ID_RE.match(value):
        return value

    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or parsed.username or parsed.password or parsed.port is not None:
        raise ValueError(f"Could not extract a valid 11-character YouTube video ID from: {raw!r}")
    host = (parsed.hostname or "").lower()
    path = parsed.path or ""

    if host in _YOUTU_BE_HOSTS:
        candidate = path.strip("/").split("/")[0]
        if VIDEO_ID_RE.match(candidate):
            return candidate

    if host in _YOUTUBE_VIDEO_HOSTS:
        qs = parse_qs(parsed.query)
        if "v" in qs and qs["v"] and VIDEO_ID_RE.match(qs["v"][0]):
            return qs["v"][0]
        parts = [p for p in path.split("/") if p]
        if len(parts) >= 2 and parts[0] in {"shorts", "embed", "live", "v"}:
            if VIDEO_ID_RE.match(parts[1]):
                return parts[1]

    raise ValueError(f"Could not extract a valid 11-character YouTube video ID from: {raw!r}")


def normalize_channel_ref(raw: str) -> tuple[str, str]:
    """Normalize a channel ID, @handle, or YouTube channel URL into (kind, value).

    Returns one of:
      ("id", "UC...")
      ("handle", "@name")
      ("url", "https://www.youtube.com/...")

    Rejects non-YouTube hosts, userinfo, and custom ports to prevent SSRF.
    """
    value = raw.strip()
    if not value:
        raise ValueError("Channel reference cannot be empty")

    if CHANNEL_ID_RE.match(value):
        return ("id", value)

    if HANDLE_RE.match(value):
        return ("handle", value)

    if value.startswith("http://") or value.startswith("https://"):
        parsed = urlparse(value)
        host = (parsed.hostname or "").lower()
        if (
            host not in _YOUTUBE_HOSTS
            or parsed.username is not None
            or parsed.password is not None
            or parsed.port is not None
        ):
            raise ValueError(f"Unsupported or non-YouTube channel URL: {raw!r}")
        parts = [p for p in (parsed.path or "").split("/") if p]
        if parts:
            if parts[0].startswith("@") and HANDLE_RE.match(parts[0]):
                return ("handle", parts[0])
            if len(parts) >= 2 and parts[0] == "channel" and CHANNEL_ID_RE.match(parts[1]):
                return ("id", parts[1])
            if (
                len(parts) >= 2
                and parts[0] in {"c", "user"}
                and _CHANNEL_PATH_SEGMENT_RE.match(parts[1])
            ):
                return ("url", f"https://www.youtube.com/{parts[0]}/{parts[1]}")
        raise ValueError(f"Unsupported YouTube channel URL path: {raw!r}")

    cleaned = re.sub(r"^@", "", value)
    if re.match(r"^[A-Za-z0-9._-]{2,60}$", cleaned):
        return ("handle", f"@{cleaned}")

    raise ValueError(f"Unsupported channel identifier: {raw!r}")


def channel_url(channel_id: str | None = None, handle: str | None = None) -> str | None:
    """Build a canonical public YouTube channel URL."""
    if handle:
        h = handle if handle.startswith("@") else f"@{handle}"
        return f"https://www.youtube.com/{h}"
    if channel_id:
        return f"https://www.youtube.com/channel/{channel_id}"
    return None


def video_url(video_id: str, start_seconds: int | None = None) -> str:
    """Build a canonical YouTube watch URL (optionally with a timestamp)."""
    base = f"https://www.youtube.com/watch?v={video_id}"
    if start_seconds is not None and start_seconds >= 0:
        return f"{base}&t={int(start_seconds)}s"
    return base


def thumbnail_urls(video_id: str) -> dict[str, str]:
    """Return standard public YouTube thumbnail URLs for a video ID."""
    return {
        "medium": f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg",
        "high": f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
    }


def youtube_search_url(
    query: str, *, recency: str | None = None, sort: str = "relevance"
) -> str | None:
    """Build a YouTube search URL with a server-side recency `sp` filter, or None if unfiltered."""
    cleaned_query = (query or "").strip()
    if not cleaned_query or not recency:
        return None
    sp = _YOUTUBE_SEARCH_RECENCY_SP.get(recency.strip().lower())
    if not sp:
        return None
    return f"https://www.youtube.com/results?search_query={quote_plus(cleaned_query)}&sp={sp}"


def recency_cutoff(token: str | None, now: datetime | None = None) -> datetime | None:
    """Convert a recency token (week|month|trimester|semester|year) or ISO date to UTC cutoff."""
    if not token:
        return None
    normalized = token.strip().lower()
    ref = now or datetime.now(timezone.utc)
    if normalized in RECENCY_DAYS:
        return ref - timedelta(days=RECENCY_DAYS[normalized])
    try:
        dt = datetime.fromisoformat(token.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError as exc:
        allowed = ", ".join(RECENCY_DAYS.keys())
        raise ValueError(
            f"Invalid recency token {token!r}. Expected one of: {allowed} (or ISO date)."
        ) from exc


def parse_iso_datetime(value: str | None) -> datetime | None:
    """Parse an ISO8601 timestamp or yt-dlp YYYYMMDD string into a UTC datetime."""
    if not value:
        return None
    s = value.strip()
    if re.match(r"^\d{8}$", s):
        return datetime(int(s[:4]), int(s[4:6]), int(s[6:8]), tzinfo=timezone.utc)
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def matches_exclude_terms(text: str, exclude_terms: list[str] | None) -> bool:
    """Return True if any exclude term matches whole word/phrase in text (case-insensitive)."""
    if not exclude_terms or not text:
        return False
    lowered = text.lower()
    for term in exclude_terms:
        t = term.strip().lower()
        if not t:
            continue
        if re.search(rf"(?<!\w){re.escape(t)}(?!\w)", lowered):
            return True
    return False


class ChannelAboutMeta(TypedDict, total=False):
    """Structured channel metadata parsed from YouTube's public /about page."""

    subscribers: int
    videoCount: int
    totalViews: int
    joinedDate: str
    country: str


class RssVideoEntry(TypedDict, total=False):
    """Per-video metadata parsed from YouTube's public Atom RSS feed."""

    publishedAt: str
    viewCount: int


_ABBREV_MULTIPLIERS: dict[str, int] = {
    "K": 1_000,
    "M": 1_000_000,
    "B": 1_000_000_000,
}
_COUNT_RE = re.compile(r"(\d[\d,]*(?:\.\d+)?)(?:\s*([KMB])(?![A-Za-z]))?", re.IGNORECASE)
_RSS_ENTRY_RE = re.compile(r"<entry>([\s\S]*?)</entry>")
_RSS_VIDEO_ID_RE = re.compile(r"<yt:videoId>([A-Za-z0-9_-]{11})</yt:videoId>")
_RSS_PUBLISHED_RE = re.compile(r"<published>([^<]+)</published>")
_RSS_VIEWS_RE = re.compile(r"<media:statistics\b[^>]*\bviews=[\"']([\d,]+)[\"']")


def parse_abbreviated_count(text: str | None) -> int | None:
    """Parse abbreviated or formatted counts like '8.83M subscribers', '253 videos', '809,078,187 views'."""
    if not text:
        return None
    m = _COUNT_RE.search(text)
    if not m:
        return None
    value = float(m.group(1).replace(",", ""))
    suffix = m.group(2)
    multiplier = _ABBREV_MULTIPLIERS[suffix.upper()] if suffix else 1
    return round(value * multiplier)


def parse_joined_date(text: str | None) -> str | None:
    """Parse YouTube joined date text like 'Joined Mar 3, 2015' or 'Mar 3, 2015' into a UTC ISO8601 string."""
    if not text:
        return None
    cleaned = re.sub(r"^joined\s*:?\s*", "", text.strip(), flags=re.IGNORECASE).strip()
    if not cleaned:
        return None
    cleaned = re.sub(r"\bSept\.?\b", "Sep", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b([A-Za-z]{3})\.", r"\1", cleaned)
    for fmt in ("%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%d %B %Y", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(cleaned, fmt).replace(tzinfo=timezone.utc)
            return dt.isoformat()
        except ValueError:
            continue
    dt = parse_iso_datetime(cleaned)
    return dt.isoformat() if dt else None


def _extract_yt_text(value: Any) -> str | None:
    """Extract display text from a YouTube JSON field (plain string, content, simpleText, or runs)."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        content = value.get("content")
        if isinstance(content, str):
            return content
        simple = value.get("simpleText")
        if isinstance(simple, str):
            return simple
        runs = value.get("runs")
        if isinstance(runs, list):
            parts = [r.get("text", "") for r in runs if isinstance(r, dict) and isinstance(r.get("text"), str)]
            joined = "".join(parts)
            return joined if joined else None
    return None


def _iter_json_field_values(html: str, key: str) -> list[Any]:
    """Decode JSON values immediately following '\"<key>\":' occurrences in an HTML document."""
    decoder = json.JSONDecoder()
    pattern = re.compile(rf'"{re.escape(key)}"\s*:\s*')
    values: list[Any] = []
    for match in pattern.finditer(html):
        pos = match.end()
        try:
            val, _ = decoder.raw_decode(html, pos)
            values.append(val)
        except json.JSONDecodeError:
            continue
    return values


def parse_about_page_metadata(html: str) -> ChannelAboutMeta:
    """Extract channel stats and metadata from YouTube's /about page HTML.

    Supports modern `aboutChannelViewModel` JSON payloads as well as legacy
    `channelAboutFullMetadataRenderer` (`simpleText` / `runs`) structures.
    """
    if not html:
        return {}

    containers: list[dict[str, Any]] = []
    for container_key in ("aboutChannelViewModel", "channelAboutFullMetadataRenderer"):
        for val in _iter_json_field_values(html, container_key):
            if isinstance(val, dict):
                containers.append(val)

    meta: ChannelAboutMeta = {}

    def apply_from_mapping(mapping: dict[str, Any]) -> None:
        if "subscribers" not in meta:
            subs = parse_abbreviated_count(_extract_yt_text(mapping.get("subscriberCountText")))
            if subs is not None:
                meta["subscribers"] = subs
        if "videoCount" not in meta:
            vcount = parse_abbreviated_count(_extract_yt_text(mapping.get("videoCountText")))
            if vcount is not None:
                meta["videoCount"] = vcount
        if "totalViews" not in meta:
            views = parse_abbreviated_count(_extract_yt_text(mapping.get("viewCountText")))
            if views is not None:
                meta["totalViews"] = views
        if "joinedDate" not in meta:
            joined = parse_joined_date(_extract_yt_text(mapping.get("joinedDateText")))
            if joined is not None:
                meta["joinedDate"] = joined
        if "country" not in meta:
            country_raw = _extract_yt_text(mapping.get("country"))
            if country_raw and country_raw.strip():
                meta["country"] = country_raw.strip()

    for container in containers:
        apply_from_mapping(container)

    # Channel-specific keys are safe to scan across the page (e.g., legacy c4TabbedHeaderRenderer)
    if "subscribers" not in meta:
        for val in _iter_json_field_values(html, "subscriberCountText"):
            subs = parse_abbreviated_count(_extract_yt_text(val))
            if subs is not None:
                meta["subscribers"] = subs
                break
    if "videoCount" not in meta:
        for val in _iter_json_field_values(html, "videoCountText"):
            vcount = parse_abbreviated_count(_extract_yt_text(val))
            if vcount is not None:
                meta["videoCount"] = vcount
                break
    if "joinedDate" not in meta:
        for val in _iter_json_field_values(html, "joinedDateText"):
            joined = parse_joined_date(_extract_yt_text(val))
            if joined is not None:
                meta["joinedDate"] = joined
                break

    # Only fall back to bare page-wide scans for viewCountText/country when no About container
    # was found, avoiding false matches against unrelated video cards or locale ytcfg blobs.
    if not containers:
        for val in _iter_json_field_values(html, "viewCountText"):
            views = parse_abbreviated_count(_extract_yt_text(val))
            if views is not None:
                meta["totalViews"] = views
                break
        for val in _iter_json_field_values(html, "country"):
            country_raw = _extract_yt_text(val)
            if country_raw and country_raw.strip():
                meta["country"] = country_raw.strip()
                break

    return meta


def parse_rss_feed(xml_text: str) -> dict[str, RssVideoEntry]:
    """Parse YouTube's public Atom RSS feed XML into {videoId: {publishedAt, viewCount}}."""
    if not xml_text:
        return {}
    entries: dict[str, RssVideoEntry] = {}
    for block in _RSS_ENTRY_RE.findall(xml_text):
        vid_m = _RSS_VIDEO_ID_RE.search(block)
        if not vid_m:
            continue
        item: RssVideoEntry = {}
        pub_m = _RSS_PUBLISHED_RE.search(block)
        if pub_m and pub_m.group(1).strip():
            item["publishedAt"] = pub_m.group(1).strip()
        views_m = _RSS_VIEWS_RE.search(block)
        if views_m:
            item["viewCount"] = int(views_m.group(1).replace(",", ""))
        if item:
            entries[vid_m.group(1)] = item
    return entries


_DURATION_TEXT_RE = re.compile(r"^(?:(\d+):)?(\d+):(\d+)$")
_RELATIVE_TIME_RE = re.compile(
    r"(\d+)\s*(s|sec|secs|second|seconds|m|min|mins|minute|minutes|h|hr|hrs|hour|hours|d|day|days|w|wk|wks|week|weeks|mo|mos|month|months|y|yr|yrs|year|years)\b",
    re.IGNORECASE,
)


def parse_duration_text(text: str | None) -> int | None:
    """Parse YouTube clock duration strings like '8:18' or '1:02:03' into seconds."""
    if not text:
        return None
    m = _DURATION_TEXT_RE.match(text.strip())
    if not m:
        return None
    hours = int(m.group(1) or 0)
    minutes = int(m.group(2))
    seconds = int(m.group(3))
    return hours * 3600 + minutes * 60 + seconds


def parse_relative_time_text(text: str | None, *, now: datetime | None = None) -> str | None:
    """Convert YouTube relative publish text like '3mo ago' or '2 weeks ago' to an approximate UTC ISO timestamp."""
    if not text:
        return None
    m = _RELATIVE_TIME_RE.search(text)
    if not m:
        return None
    amount = int(m.group(1))
    unit = m.group(2).lower()
    ref = now or datetime.now(timezone.utc)
    if unit.startswith("s"):
        delta = timedelta(seconds=amount)
    elif unit.startswith("mo"):
        delta = timedelta(days=amount * 30)
    elif unit.startswith("m"):
        delta = timedelta(minutes=amount)
    elif unit.startswith("h"):
        delta = timedelta(hours=amount)
    elif unit.startswith("d"):
        delta = timedelta(days=amount)
    elif unit.startswith("w"):
        delta = timedelta(weeks=amount)
    elif unit.startswith("y"):
        delta = timedelta(days=amount * 365)
    else:
        return None
    return (ref - delta).replace(microsecond=0).isoformat()


def parse_search_results_html(
    html: str,
    *,
    limit: int = 30,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Extract normalized video hits from a YouTube /results HTML page's ytInitialData."""
    if not html:
        return []
    m = re.search(r"var\s+ytInitialData\s*=\s*", html)
    if not m:
        return []
    decoder = json.JSONDecoder()
    try:
        data, _ = decoder.raw_decode(html, m.end())
    except json.JSONDecodeError:
        return []

    hits: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    def _walk(obj: Any) -> None:
        if len(hits) >= limit:
            return
        if isinstance(obj, dict):
            vr = obj.get("videoRenderer")
            if isinstance(vr, dict):
                vid = vr.get("videoId")
                if isinstance(vid, str) and VIDEO_ID_RE.match(vid) and vid not in seen_ids:
                    seen_ids.add(vid)
                    title = "".join(
                        str(r.get("text") or "")
                        for r in (vr.get("title") or {}).get("runs") or []
                        if isinstance(r, dict)
                    ).strip()
                    owner_runs = (vr.get("ownerText") or {}).get("runs") or []
                    owner = owner_runs[0] if owner_runs and isinstance(owner_runs[0], dict) else {}
                    browse_ep = (owner.get("navigationEndpoint") or {}).get("browseEndpoint") or {}
                    cid = browse_ep.get("browseId")
                    canonical_url = str(browse_ep.get("canonicalBaseUrl") or "")
                    handle = canonical_url.lstrip("/") if canonical_url.startswith("/@") else None
                    view_text = _extract_yt_text(vr.get("viewCountText"))
                    len_text = _extract_yt_text(vr.get("lengthText"))
                    pub_text = _extract_yt_text(vr.get("publishedTimeText"))
                    dur = parse_duration_text(len_text)
                    hits.append(
                        {
                            "id": vid,
                            "title": title,
                            "description": "",
                            "channelId": cid,
                            "channelTitle": owner.get("text"),
                            "channelHandle": handle,
                            "publishedAt": parse_relative_time_text(pub_text, now=now),
                            "durationSeconds": dur,
                            "viewCount": parse_abbreviated_count(view_text),
                            "isShort": bool(dur is not None and dur <= 60),
                            "url": video_url(vid),
                            "thumbnails": thumbnail_urls(vid),
                        }
                    )
            for v in obj.values():
                _walk(v)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item)

    _walk(data)
    return hits
