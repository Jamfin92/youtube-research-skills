"""High-level YouTube research workflows combining live discovery, baselines, and SQLite cache."""

from __future__ import annotations

import asyncio
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from .backends import YouTubeBackend
from .models import (
    DEFAULT_EXCLUDE_TERMS,
    channel_url,
    matches_exclude_terms,
    parse_iso_datetime,
    recency_cutoff,
)
from .sponsors import extract_monetization_entities, summarize_channel_monetization
from .stats import (
    compile_title_pattern,
    compute_channel_metrics,
    compute_niche_formula_scores,
    extract_title_formulas,
    jaccard_similarity,
    percentile,
    title_pattern_to_query,
    tokenize_topics,
)
from .storage import ResearchStore


class YouTubeResearchService:
    """Orchestrates all 14 MCP tools over live YouTube data + local SQLite index."""

    def __init__(
        self,
        backend: YouTubeBackend | None = None,
        store: ResearchStore | None = None,
    ) -> None:
        self.backend = backend or YouTubeBackend()
        self.store = store or ResearchStore()

    def get_server_status(self) -> dict[str, Any]:
        return {
            "server": "youtube-research-mcp",
            "billing": "free_self_hosted",
            "creditsRemaining": "unlimited",
            "backend": self.backend.status(),
            "localIndex": self.store.stats(),
            "unavailableProprietaryFields": [
                "audienceDemographics (age, gender, income, region — private to YouTube Studio)",
                "adsenseStatus / lostAdsDate (private)",
                "rpmBand / monthlyAdRevenue (private)",
                "terminatedChannelsArchive (YouTube removes terminated channels)",
                "mlClassifications (madeWithAI / faceless / contentAuthenticity — judge from thumbnails & transcripts)",
            ],
        }

    # ------------------------------------------------------------------
    # Direct Read Tools
    # ------------------------------------------------------------------

    async def get_channel(
        self,
        channel_id_or_handle: str,
        *,
        max_videos: int = 60,
        inspect_descriptions: int = 3,
    ) -> dict[str, Any]:
        raw = await self.backend.fetch_channel_with_videos(
            channel_id_or_handle, tab="videos", max_videos=max_videos
        )
        profile = dict(raw["channel"])
        videos = [dict(v) for v in raw["videos"]]

        # Sample top/recent videos for monetization detection & fallback metadata (best-effort)
        video_entities: list[dict[str, list[dict[str, Any]]]] = []
        if inspect_descriptions > 0 and videos:
            sample_ids = [v["id"] for v in videos[:inspect_descriptions]]
            tasks = [
                self._safe_fetch_video(vid, include_sponsorblock=True)
                for vid in sample_ids
            ]
            fetched_details = await asyncio.gather(*tasks)
            details_by_id = {d["id"]: d for d in fetched_details if d}
            for v in videos:
                det = details_by_id.get(v["id"])
                if not det:
                    continue
                if profile.get("subscribers") is None and det.get("channelSubscribers") is not None:
                    profile["subscribers"] = det["channelSubscribers"]
                v["description"] = det.get("description", "")
                v["publishedAt"] = det.get("publishedAt") or v.get("publishedAt")
                if v.get("viewCount") is None and det.get("viewCount") is not None:
                    v["viewCount"] = det["viewCount"]
                v["likeCount"] = det.get("likeCount")
                v["commentCount"] = det.get("commentCount")
                v["tags"] = det.get("tags") or []
                v["defaultAudioLanguage"] = det.get("defaultAudioLanguage")
                v["sponsorBlockSegments"] = det.get("sponsorBlockSegments") or []
                ents = extract_monetization_entities(
                    v["description"],
                    channel_handle=profile.get("handle"),
                    channel_title=profile.get("title"),
                    has_sponsorblock_sponsor=any(
                        s.get("category") == "sponsor" for s in v["sponsorBlockSegments"]
                    ),
                )
                v["monetization"] = ents
                video_entities.append(ents)

        stats, enriched_videos = compute_channel_metrics(
            videos, subscribers=profile.get("subscribers")
        )
        profile.update(stats)
        profile["topics"] = tokenize_topics(
            [profile.get("description") or ""]
            + [v.get("title") or "" for v in enriched_videos[:40]]
            + (profile.get("tags") or [])
        )

        profile["monetization"] = summarize_channel_monetization(video_entities)
        profile["audienceEstimate"] = None
        profile["rpmEstimate"] = None
        profile["adsenseStatus"] = None

        self.store.upsert_channel(profile, record_snapshot=True)
        self.store.upsert_videos(enriched_videos)

        return {
            "channel": profile,
            "videos": enriched_videos,
            "dataSource": "live_youtube",
            "unavailableFields": ["audienceEstimate", "rpmEstimate", "adsenseStatus"],
        }

    async def get_channel_shorts(
        self,
        channel_id_or_handle: str,
        *,
        max_videos: int = 40,
    ) -> dict[str, Any]:
        raw = await self.backend.fetch_channel_with_videos(
            channel_id_or_handle, tab="shorts", max_videos=max_videos
        )
        profile = dict(raw["channel"])
        stats, enriched = compute_channel_metrics(
            raw["videos"], subscribers=profile.get("subscribers")
        )
        self.store.upsert_videos(enriched)
        return {
            "channel": {
                "channelId": profile.get("channelId"),
                "handle": profile.get("handle"),
                "title": profile.get("title"),
                "subscribers": profile.get("subscribers"),
                "url": profile.get("url"),
                "shortsStats": stats,
            },
            "shorts": enriched,
            "dataSource": "live_youtube",
        }

    async def get_video(
        self,
        video_id_or_url: str,
        *,
        include_sponsorblock: bool = True,
    ) -> dict[str, Any]:
        video = await self.backend.fetch_video(
            video_id_or_url, include_sponsorblock=include_sponsorblock
        )
        ents = extract_monetization_entities(
            video.get("description") or "",
            channel_handle=video.get("channelHandle"),
            channel_title=video.get("channelTitle"),
            has_sponsorblock_sponsor=any(
                s.get("category") == "sponsor" for s in (video.get("sponsorBlockSegments") or [])
            ),
        )
        video["monetization"] = ents

        # Attach ratio vs cached channel baseline if already indexed
        if video.get("channelId"):
            cached_ch = self.store.get_channel(video["channelId"])
            if cached_ch and cached_ch.get("averageViews") and video.get("viewCount") is not None:
                video["averageViewsRatio"] = round(
                    video["viewCount"] / cached_ch["averageViews"], 2
                )
                if cached_ch.get("medianViews"):
                    video["medianViewsRatio"] = round(
                        video["viewCount"] / cached_ch["medianViews"], 2
                    )
                video["isOutlier"] = video["averageViewsRatio"] >= 2.0

        self.store.upsert_videos([video])
        return video

    async def get_video_transcript(
        self,
        video_id_or_url: str,
        *,
        languages: list[str] | None = None,
        max_seconds: int | None = None,
    ) -> dict[str, Any]:
        return await self.backend.fetch_transcript(
            video_id_or_url, languages=languages, max_seconds=max_seconds
        )

    async def get_video_comments(
        self,
        video_id_or_url: str,
        *,
        max_comments: int = 100,
        sort: str = "top",
    ) -> dict[str, Any]:
        return await self.backend.fetch_comments(
            video_id_or_url, max_comments=max_comments, sort=sort
        )

    # ------------------------------------------------------------------
    # Discovery & Analytics Tools
    # ------------------------------------------------------------------

    async def _hydrate_channel_baseline(
        self,
        channel_id: str,
        *,
        cache_hours: float = 24.0,
        max_videos: int = 30,
    ) -> dict[str, Any] | None:
        cached = self.store.get_channel(channel_id, max_age_hours=cache_hours)
        if cached and cached.get("averageViews") is not None:
            return cached
        try:
            res = await self.get_channel(
                channel_id, max_videos=max_videos, inspect_descriptions=0
            )
            return res["channel"]
        except Exception:
            return cached

    async def _safe_fetch_video(
        self, vid: str, *, include_sponsorblock: bool = True
    ) -> dict[str, Any] | None:
        try:
            return await self.backend.fetch_video(
                vid, include_sponsorblock=include_sponsorblock
            )
        except Exception:
            return None

    async def search_outliers(
        self,
        query: list[str] | str | None = None,
        *,
        published_at_from: str | None = "trimester",
        size: int = 20,
        from_offset: int = 0,
        view_count_from: int = 5000,
        average_views_ratio_from: float | None = 1.5,
        average_views_ratio_to: float | None = None,
        subscribers_count_from: int | None = None,
        subscribers_count_to: int | None = None,
        channel_video_count_to: int | None = None,
        title_pattern: str | None = None,
        exclude_keyword: list[str] | None = None,
        language: str | None = None,
        video_type: str = "video",
        sort_by: str = "ratio",
    ) -> dict[str, Any]:
        queries = [query] if isinstance(query, str) else list(query or [])
        pattern_re = compile_title_pattern(title_pattern) if title_pattern else None
        if title_pattern and not queries:
            queries = [title_pattern_to_query(title_pattern)]
        if not queries:
            raise ValueError("Provide at least one search query or a title_pattern.")

        cutoff = recency_cutoff(published_at_from)
        excludes = exclude_keyword if exclude_keyword is not None else list(DEFAULT_EXCLUDE_TERMS)

        # 1. Gather candidate videos from live YouTube search + local SQLite cache
        candidates_by_id: dict[str, dict[str, Any]] = {}
        search_limit = min(40, max(20, size + from_offset + 15))
        for q in queries[:3]:
            raw_hits = await self.backend.search_videos_raw(
                q,
                limit=search_limit,
                published_after=cutoff,
                recency=published_at_from,
                sort="views" if sort_by == "views" else "relevance",
                language=language,
            )
            for h in raw_hits:
                candidates_by_id.setdefault(h["id"], h)

        for cached in self.store.search_cached_videos(queries, limit=60):
            candidates_by_id.setdefault(cached["id"], cached)

        # 2. Pre-filter by type, views, excludes, and titlePattern
        filtered_candidates: list[dict[str, Any]] = []
        for v in candidates_by_id.values():
            if video_type == "video" and v.get("isShort"):
                continue
            if video_type == "short" and not v.get("isShort"):
                continue
            if view_count_from and v.get("viewCount") is not None and v["viewCount"] < view_count_from:
                continue
            if matches_exclude_terms(v.get("title") or "", excludes):
                continue
            if pattern_re and not pattern_re.search(v.get("title") or ""):
                continue
            if cutoff and v.get("publishedAt"):
                pub = parse_iso_datetime(v["publishedAt"])
                if pub and pub < cutoff:
                    continue
            filtered_candidates.append(v)

        # 3. Hydrate unique candidate channels (capped to keep latency reasonable)
        unique_cids: list[str] = []
        for v in filtered_candidates:
            cid = v.get("channelId")
            if cid and cid not in unique_cids:
                unique_cids.append(cid)
            if len(unique_cids) >= 18:
                break

        channel_results = await asyncio.gather(
            *(self._hydrate_channel_baseline(cid) for cid in unique_cids)
        )
        channels_by_id = {
            cid: ch for cid, ch in zip(unique_cids, channel_results) if ch is not None
        }

        hydrated_videos_by_id: dict[str, dict[str, Any]] = {}
        for cid in channels_by_id:
            for cv in self.store.get_channel_videos(cid):
                if cv.get("id"):
                    hydrated_videos_by_id[cv["id"]] = cv

        # 4. Compute exact outlier ratio per candidate and apply channel filters
        scored_hits: list[dict[str, Any]] = []
        for v in filtered_candidates:
            cid = v.get("channelId")
            ch = channels_by_id.get(cid) if cid else None
            if not ch or not ch.get("averageViews"):
                continue

            published_at = v.get("publishedAt")
            if not published_at:
                cached_vid = hydrated_videos_by_id.get(v["id"])
                if cached_vid and cached_vid.get("publishedAt"):
                    published_at = cached_vid["publishedAt"]
            if cutoff and published_at:
                pub = parse_iso_datetime(published_at)
                if pub and pub < cutoff:
                    continue

            subs = ch.get("subscribers")
            vcount = ch.get("videoCount")
            if subscribers_count_from is not None and (subs is None or subs < subscribers_count_from):
                continue
            if subscribers_count_to is not None and (subs is None or subs > subscribers_count_to):
                continue
            if channel_video_count_to is not None and (vcount is None or vcount > channel_video_count_to):
                continue

            vc = v.get("viewCount")
            if vc is None:
                continue
            avg_ratio = round(vc / ch["averageViews"], 2)
            med_ratio = (
                round(vc / ch["medianViews"], 2) if ch.get("medianViews") else None
            )
            if average_views_ratio_from is not None and avg_ratio < average_views_ratio_from:
                continue
            if average_views_ratio_to is not None and avg_ratio > average_views_ratio_to:
                continue

            hit = dict(v)
            if published_at and not hit.get("publishedAt"):
                hit["publishedAt"] = published_at
            hit["channelHandle"] = ch.get("handle") or hit.get("channelHandle")
            hit["channelTitle"] = ch.get("title") or hit.get("channelTitle")
            hit["channelUrl"] = channel_url(cid, hit.get("channelHandle"))
            hit["channelSubscribers"] = subs
            hit["channelAverageViews"] = ch.get("averageViews")
            hit["channelMedianViews"] = ch.get("medianViews")
            hit["channelVideoCount"] = vcount
            hit["averageViewsRatio"] = avg_ratio
            hit["medianViewsRatio"] = med_ratio
            hit["isOutlier"] = avg_ratio >= 2.0
            scored_hits.append(hit)

        self.store.upsert_videos(scored_hits)

        if sort_by == "views":
            scored_hits.sort(key=lambda x: x.get("viewCount") or 0, reverse=True)
        elif sort_by == "date":
            scored_hits.sort(key=lambda x: x.get("publishedAt") or "", reverse=True)
        else:
            scored_hits.sort(
                key=lambda x: (x.get("averageViewsRatio") or 0.0, x.get("viewCount") or 0),
                reverse=True,
            )

        page = scored_hits[from_offset : from_offset + size]
        return {
            "query": queries,
            "filtersApplied": {
                "publishedAtFrom": published_at_from,
                "viewCountFrom": view_count_from,
                "averageViewsRatioFrom": average_views_ratio_from,
                "averageViewsRatioTo": average_views_ratio_to,
                "subscribersCountFrom": subscribers_count_from,
                "subscribersCountTo": subscribers_count_to,
                "channelVideoCountTo": channel_video_count_to,
                "titlePattern": title_pattern,
                "videoType": video_type,
            },
            "totalMatched": len(scored_hits),
            "channelsEvaluated": len(channels_by_id),
            "hits": page,
            "dataSource": "live_youtube_plus_local_index",
            "note": "Outlier ratios are computed live against each channel's recent video average. Quality/AI classification is not pre-indexed; inspect thumbnails and titles.",
        }

    async def search_channels(
        self,
        query: list[str] | str | None = None,
        *,
        published_at_from: str | None = None,
        joined_date_from: str | None = None,
        subscribers_from: int | None = None,
        subscribers_to: int | None = None,
        average_views_from: int | None = None,
        median_views_from: int | None = None,
        avg_views_to_subscribers_ratio_from: float | None = None,
        videos_count_from: int | None = None,
        exclude_niche: list[str] | None = None,
        language: str | None = None,
        sort_by: str = "ratio",
        size: int = 20,
        from_offset: int = 0,
    ) -> dict[str, Any]:
        queries = [query] if isinstance(query, str) else list(query or [])
        excludes = exclude_niche if exclude_niche is not None else list(DEFAULT_EXCLUDE_TERMS)

        # Fast path: handle lookup (e.g. ["@mrbeast"])
        if len(queries) == 1 and queries[0].strip().startswith("@"):
            ch_res = await self.get_channel(queries[0].strip(), max_videos=30, inspect_descriptions=3)
            return {
                "query": queries,
                "totalMatched": 1,
                "hits": [ch_res["channel"]],
                "dataSource": "live_youtube_handle_lookup",
                "unavailableFields": ["audienceEstimate", "rpmEstimate", "adsenseStatus"],
            }

        # Discover candidate channels via live YouTube video search + local SQLite index
        candidate_cids: list[str] = []
        if queries:
            for q in queries[:3]:
                raw_hits = await self.backend.search_videos_raw(
                    q, limit=30, language=language
                )
                for h in raw_hits:
                    cid = h.get("channelId")
                    if cid and cid not in candidate_cids:
                        candidate_cids.append(cid)
                    if len(candidate_cids) >= 24:
                        break
            for cached in self.store.search_cached_channels(queries, limit=30):
                cid = cached["channelId"]
                if cid not in candidate_cids:
                    candidate_cids.append(cid)
        else:
            for cached in self.store.search_cached_channels([], limit=40):
                candidate_cids.append(cached["channelId"])

        hydrated = await asyncio.gather(
            *(self._hydrate_channel_baseline(cid) for cid in candidate_cids[:24])
        )
        channels = [c for c in hydrated if c is not None]

        joined_cutoff = recency_cutoff(joined_date_from or published_at_from)
        matched: list[dict[str, Any]] = []
        for ch in channels:
            text_blob = " ".join(
                [ch.get("title") or "", ch.get("description") or ""] + (ch.get("topics") or [])
            )
            if matches_exclude_terms(text_blob, excludes):
                continue
            subs = ch.get("subscribers")
            avg_v = ch.get("averageViews")
            med_v = ch.get("medianViews")
            vts = ch.get("viewsToSubscribersRatio")
            vcount = ch.get("videoCount")

            if subscribers_from is not None and (subs is None or subs < subscribers_from):
                continue
            if subscribers_to is not None and (subs is None or subs > subscribers_to):
                continue
            if average_views_from is not None and (avg_v is None or avg_v < average_views_from):
                continue
            if median_views_from is not None and (med_v is None or med_v < median_views_from):
                continue
            if avg_views_to_subscribers_ratio_from is not None and (
                vts is None or vts < avg_views_to_subscribers_ratio_from
            ):
                continue
            if videos_count_from is not None and (vcount is None or vcount < videos_count_from):
                continue
            if joined_cutoff and ch.get("joinedDate"):
                jd = parse_iso_datetime(ch["joinedDate"])
                if jd and jd < joined_cutoff:
                    continue
            matched.append(ch)

        if sort_by == "foundAt":
            matched.sort(key=lambda c: c.get("firstFoundAt") or "", reverse=True)
        elif sort_by == "subscribers":
            matched.sort(key=lambda c: c.get("subscribers") or 0, reverse=True)
        elif sort_by == "views":
            matched.sort(key=lambda c: c.get("medianViews") or 0, reverse=True)
        else:
            matched.sort(
                key=lambda c: (
                    c.get("viewsToSubscribersRatio") or 0.0,
                    c.get("medianViews") or 0,
                ),
                reverse=True,
            )

        page = matched[from_offset : from_offset + size]
        return {
            "query": queries,
            "totalMatched": len(matched),
            "hits": page,
            "dataSource": "live_youtube_plus_local_index",
            "unavailableFields": ["audienceEstimate", "rpmEstimate", "adsenseStatus"],
            "note": (
                "Open discovery without a query searches your local SQLite index; pass a topic query for live YouTube discovery."
                if not queries
                else None
            ),
        }

    async def search_related_channels(
        self,
        related_channel_id: str,
        *,
        subscribers_from: int | None = None,
        subscribers_to: int | None = None,
        exclude_niche: list[str] | None = None,
        size: int = 20,
        terminated: bool = False,
        monetization_changed: bool = False,
    ) -> dict[str, Any]:
        if terminated or monetization_changed:
            return {
                "seedChannel": related_channel_id,
                "hits": [],
                "totalMatched": 0,
                "unavailable": True,
                "reason": (
                    "Public YouTube does not expose terminated channels or historical AdSense loss dates. "
                    "Score channel risk against live YouTube monetization policies and manual peer checks."
                ),
            }

        seed_data = await self.get_channel(related_channel_id, max_videos=30, inspect_descriptions=0)
        seed_ch = seed_data["channel"]
        seed_cid = seed_ch.get("channelId")
        seed_topics = seed_ch.get("topics") or tokenize_topics(
            [v.get("title") or "" for v in seed_data["videos"][:25]]
        )
        seed_token_set = set(seed_topics)

        # Build 2 focused discovery queries from the seed's top topics
        search_queries: list[str] = []
        if len(seed_topics) >= 2:
            search_queries.append(" ".join(seed_topics[:3]))
        if len(seed_topics) >= 4:
            search_queries.append(" ".join(seed_topics[2:5]))
        if not search_queries and seed_ch.get("title"):
            search_queries.append(seed_ch["title"])

        candidate_cids: list[str] = []
        for q in search_queries:
            raw_hits = await self.backend.search_videos_raw(q, limit=25)
            for h in raw_hits:
                cid = h.get("channelId")
                if cid and cid != seed_cid and cid not in candidate_cids:
                    candidate_cids.append(cid)

        hydrated = await asyncio.gather(
            *(self._hydrate_channel_baseline(cid) for cid in candidate_cids[:20])
        )
        excludes = exclude_niche if exclude_niche is not None else list(DEFAULT_EXCLUDE_TERMS)

        scored: list[dict[str, Any]] = []
        for ch in hydrated:
            if not ch or ch.get("channelId") == seed_cid:
                continue
            subs = ch.get("subscribers")
            if subscribers_from is not None and (subs is None or subs < subscribers_from):
                continue
            if subscribers_to is not None and (subs is None or subs > subscribers_to):
                continue
            blob = " ".join([ch.get("title") or ""] + (ch.get("topics") or []))
            if matches_exclude_terms(blob, excludes):
                continue
            ch_tokens = set(ch.get("topics") or [])
            sim = jaccard_similarity(seed_token_set, ch_tokens)
            item = dict(ch)
            item["similarityScore"] = sim
            scored.append(item)

        scored.sort(
            key=lambda c: (c.get("similarityScore", 0.0), c.get("medianViews") or 0),
            reverse=True,
        )
        return {
            "seedChannel": {
                "channelId": seed_cid,
                "handle": seed_ch.get("handle"),
                "title": seed_ch.get("title"),
                "subscribers": seed_ch.get("subscribers"),
                "topics": seed_topics,
            },
            "queriesUsed": search_queries,
            "totalMatched": len(scored),
            "hits": scored[:size],
            "dataSource": "live_topic_similarity",
        }

    async def search_related_outliers(
        self,
        *,
        video_id: str | None = None,
        related_channel_id: str | None = None,
        title: str | None = None,
        published_at_from: str | None = "trimester",
        average_views_ratio_from: float = 1.5,
        size: int = 20,
    ) -> dict[str, Any]:
        if related_channel_id:
            rel = await self.search_related_channels(related_channel_id, size=10)
            cutoff = recency_cutoff(published_at_from)
            outliers: list[dict[str, Any]] = []
            for ch in rel.get("hits", []):
                vids = self.store.get_channel_videos(ch["channelId"], limit=30)
                for v in vids:
                    if v.get("isShort"):
                        continue
                    ratio = v.get("averageViewsRatio")
                    if ratio is None or ratio < average_views_ratio_from:
                        continue
                    if cutoff and v.get("publishedAt"):
                        pub = parse_iso_datetime(v["publishedAt"])
                        if pub and pub < cutoff:
                            continue
                    item = dict(v)
                    item["channelSubscribers"] = ch.get("subscribers")
                    item["channelAverageViews"] = ch.get("averageViews")
                    item["channelSimilarityScore"] = ch.get("similarityScore")
                    outliers.append(item)
            outliers.sort(
                key=lambda x: (x.get("averageViewsRatio") or 0.0, x.get("viewCount") or 0),
                reverse=True,
            )
            return {
                "anchor": {"relatedChannelId": related_channel_id},
                "totalMatched": len(outliers),
                "hits": outliers[:size],
                "dataSource": "related_channels_baselines",
            }

        anchor_query: str | None = title
        if video_id:
            v = await self.get_video(video_id, include_sponsorblock=False)
            topics = tokenize_topics([v.get("title") or ""] + (v.get("tags") or []), top_k=5)
            anchor_query = " ".join(topics[:4]) if topics else (v.get("title") or "")

        if not anchor_query:
            raise ValueError("Provide one of: video_id, related_channel_id, or title.")

        res = await self.search_outliers(
            query=[anchor_query],
            published_at_from=published_at_from,
            average_views_ratio_from=average_views_ratio_from,
            size=size,
        )
        res["anchor"] = {"videoId": video_id, "title": title, "derivedQuery": anchor_query}
        return res

    async def search_sponsors(
        self,
        *,
        query: list[str] | str | None = None,
        related_channel_id: str | None = None,
        detection_type: str = "sponsored",
        subscribers_from: int | None = None,
        subscribers_to: int | None = None,
        sample_channels: int = 12,
        videos_per_channel: int = 3,
    ) -> dict[str, Any]:
        valid_types = {"sponsored", "affiliate", "product", "services", "newsletter", "community", "course"}
        if detection_type not in valid_types:
            raise ValueError(f"Invalid detection_type {detection_type!r}. Expected one of: {sorted(valid_types)}")

        # 1. Discover sample channels
        if related_channel_id:
            rel = await self.search_related_channels(
                related_channel_id,
                subscribers_from=subscribers_from,
                subscribers_to=subscribers_to,
                size=sample_channels,
            )
            channels = rel.get("hits", [])
        elif query:
            ch_res = await self.search_channels(
                query=query,
                subscribers_from=subscribers_from,
                subscribers_to=subscribers_to,
                size=sample_channels,
            )
            channels = ch_res.get("hits", [])
        else:
            raise ValueError("Provide either query or related_channel_id.")

        # 2. Inspect recent video descriptions + SponsorBlock for each sampled channel
        brand_map: dict[str, dict[str, Any]] = {}
        channels_checked = 0

        for ch in channels[:sample_channels]:
            cid = ch.get("channelId")
            if not cid:
                continue
            just_hydrated = False
            vids = self.store.get_channel_videos(cid, limit=videos_per_channel)
            if not vids:
                try:
                    full_ch = await self.get_channel(cid, max_videos=15, inspect_descriptions=videos_per_channel)
                    vids = full_ch["videos"][:videos_per_channel]
                    just_hydrated = True
                except Exception:
                    continue
            channels_checked += 1

            # Hydrate full descriptions for videos lacking them
            sample_vids = vids[:videos_per_channel]
            if just_hydrated:
                details = list(sample_vids)
            else:
                ready = [v for v in sample_vids if (v.get("description") or "").strip()]
                missing = [v for v in sample_vids if not (v.get("description") or "").strip()]
                fetched = (
                    [
                        d
                        for d in await asyncio.gather(
                            *(self._safe_fetch_video(v["id"], include_sponsorblock=True) for v in missing)
                        )
                        if d
                    ]
                    if missing
                    else []
                )
                details = ready + fetched

            seen_domains_on_channel: set[str] = set()
            for det in details:
                ents = extract_monetization_entities(
                    det.get("description") or "",
                    channel_handle=ch.get("handle"),
                    channel_title=ch.get("title"),
                    has_sponsorblock_sponsor=any(
                        s.get("category") == "sponsor" for s in (det.get("sponsorBlockSegments") or [])
                    ),
                )
                for entity in ents.get(detection_type, []):
                    dom = entity["domain"]
                    if dom in seen_domains_on_channel:
                        continue
                    seen_domains_on_channel.add(dom)
                    entry = brand_map.setdefault(
                        dom,
                        {
                            "name": entity["name"],
                            "domain": dom,
                            "website": entity["website"],
                            "channelsCount": 0,
                            "exampleChannels": [],
                        },
                    )
                    entry["channelsCount"] += 1
                    if len(entry["exampleChannels"]) < 6:
                        sb_sponsor = next(
                            (
                                s
                                for s in (det.get("sponsorBlockSegments") or [])
                                if s.get("category") == "sponsor"
                            ),
                            None,
                        )
                        entry["exampleChannels"].append(
                            {
                                "channelId": cid,
                                "handle": ch.get("handle"),
                                "title": ch.get("title"),
                                "subscribers": ch.get("subscribers"),
                                "channelUrl": ch.get("url"),
                                "proofVideoId": det["id"],
                                "proofVideoTitle": det.get("title"),
                                "proofVideoUrl": det.get("url"),
                                "proofLink": entity["url"],
                                "contextSnippet": entity["contextSnippet"],
                                "sponsorBlockMomentUrl": sb_sponsor["momentUrl"] if sb_sponsor else None,
                            }
                        )

        brands = sorted(
            brand_map.values(),
            key=lambda b: (b["channelsCount"], b["name"]),
            reverse=True,
        )
        return {
            "type": detection_type,
            "query": query,
            "relatedChannelId": related_channel_id,
            "channelsSampled": channels_checked,
            "brandsFound": len(brands),
            "brands": brands,
            "note": (
                "Counts are lower bounds from inspecting recent public video descriptions and SponsorBlock segments "
                "across sampled channels, not market share."
            ),
        }

    async def analyze_niche(
        self,
        *,
        query: list[str] | str | None = None,
        related_channel_id: str | None = None,
        sample_size: int = 20,
        subscribers_from: int = 500,
        language: str | None = None,
        assumed_low_rpm: float | None = None,
    ) -> dict[str, Any]:
        if bool(query) == bool(related_channel_id):
            raise ValueError("Provide exactly one of query or related_channel_id.")

        if related_channel_id:
            seed_res = await self.get_channel(related_channel_id, max_videos=30, inspect_descriptions=2)
            rel = await self.search_related_channels(
                related_channel_id,
                subscribers_from=subscribers_from,
                size=max(1, sample_size - 1),
            )
            channels = [seed_res["channel"]] + rel.get("hits", [])
        else:
            ch_res = await self.search_channels(
                query=query,
                subscribers_from=subscribers_from,
                language=language,
                size=sample_size,
            )
            channels = ch_res.get("hits", [])

        if not channels:
            return {
                "sample": {"channelCount": 0, "query": query, "relatedChannelId": related_channel_id},
                "note": "No channels matched the niche sample filters.",
            }

        # Aggregate topic tags across cohort
        topic_counter: Counter[str] = Counter()
        for c in channels:
            topic_counter.update(c.get("topics") or [])
        top_topics = [t for t, _ in topic_counter.most_common(10)]

        # Typical views per video distribution
        medians = sorted(c["medianViews"] for c in channels if c.get("medianViews") is not None)
        typical_median = round(statistics.median(medians)) if medians else None
        p25 = round(percentile(medians, 25)) if medians else None
        p75 = round(percentile(medians, 75)) if medians else None

        # Small (<10K) vs larger channels
        small = [c for c in channels if (c.get("subscribers") or 0) < 10_000]
        large = [c for c in channels if (c.get("subscribers") or 0) >= 10_000]

        def cohort_reach(group: list[dict[str, Any]]) -> dict[str, Any]:
            ratios = [c["viewsToSubscribersRatio"] for c in group if c.get("viewsToSubscribersRatio") is not None]
            beating = sum(1 for r in ratios if r >= 1.0)
            return {
                "channelCount": len(group),
                "medianViewsToSubscribersRatio": round(statistics.median(ratios), 2) if ratios else None,
                "shareBeatingSizePct": round((beating / len(ratios)) * 100.0, 1) if ratios else None,
            }

        # Newcomers (< 365 days old, where joinedDate is known) vs established
        one_year_ago = datetime.now(timezone.utc) - timedelta(days=365)
        newcomers: list[dict[str, Any]] = []
        established: list[dict[str, Any]] = []
        for c in channels:
            jd = parse_iso_datetime(c.get("joinedDate"))
            if jd is None:
                continue
            if jd >= one_year_ago:
                newcomers.append(c)
            else:
                established.append(c)

        cadences = [c["uploadsPerMonth"] for c in channels if c.get("uploadsPerMonth") is not None]
        durations = [c["averageDurationSeconds"] for c in channels if c.get("averageDurationSeconds") is not None]

        # Observed monetization across cohort
        monetization_counts: Counter[str] = Counter()
        for c in channels:
            mon = c.get("monetization") or {}
            for method in mon.get("methodsDetected") or []:
                monetization_counts[method] += 1

        cids = [c["channelId"] for c in channels if c.get("channelId")]
        momentum = self.store.compute_cohort_snapshot_momentum(cids)
        scores = compute_niche_formula_scores(channels, assumed_low_rpm=assumed_low_rpm)

        return {
            "sample": {
                "query": query,
                "relatedChannelId": related_channel_id,
                "channelCount": len(channels),
                "filtersApplied": {
                    "subscribersFrom": subscribers_from,
                    "language": language,
                },
                "topTopics": top_topics,
            },
            "viewsPerVideo": {
                "median": typical_median,
                "p25": p25,
                "p75": p75,
                "channelsCounted": len(medians),
            },
            "sizeSplit": {
                "smallUnder10K": cohort_reach(small),
                "larger10KPlus": cohort_reach(large),
            },
            "newcomerSplit": {
                "newcomersLastYear": cohort_reach(newcomers),
                "established": cohort_reach(established),
            },
            "cadence": {
                "medianUploadsPerMonth": round(statistics.median(cadences), 2) if cadences else None,
                "medianDurationSeconds": round(statistics.median(durations)) if durations else None,
            },
            "monetizationObserved": {
                "channelsWithMethod": dict(monetization_counts),
                "source": "public_descriptions_and_sponsorblock",
                "rpmBand": None,
                "adsenseShare": None,
                "lostAdsShare": None,
            },
            "localSnapshotMomentum": momentum,
            "formulaScores": scores,
            "channels": [
                {
                    "channelId": c.get("channelId"),
                    "handle": c.get("handle"),
                    "title": c.get("title"),
                    "url": c.get("url"),
                    "subscribers": c.get("subscribers"),
                    "medianViews": c.get("medianViews"),
                    "averageViews": c.get("averageViews"),
                    "viewsToSubscribersRatio": c.get("viewsToSubscribersRatio"),
                    "joinedDate": c.get("joinedDate"),
                }
                for c in channels
            ],
            "unavailableFields": [
                "rpmBand (private to YouTube Studio)",
                "adsenseShare / lostAdsShare (private)",
                "audienceDemographics (private)",
            ],
        }

    async def search_trending_formats(
        self,
        query: list[str] | str,
        *,
        published_at_from: str = "trimester",
        min_matches: int = 2,
        size: int = 15,
    ) -> dict[str, Any]:
        outlier_res = await self.search_outliers(
            query=query,
            published_at_from=published_at_from,
            average_views_ratio_from=1.2,
            view_count_from=1000,
            size=40,
        )
        hits = outlier_res.get("hits", [])
        formulas = extract_title_formulas(hits, min_matches=min_matches, size=size)
        return {
            "query": query,
            "publishedAtFrom": published_at_from,
            "outliersAnalyzed": len(hits),
            "formulasFound": len(formulas),
            "formulas": formulas,
            "note": (
                "Formulas are extracted live from outlier titles in this niche. Global multi-month growth percentage "
                "is not available from public YouTube without historical index snapshots."
            ),
        }
