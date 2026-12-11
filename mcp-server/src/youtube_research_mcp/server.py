"""MCP stdio server exposing all YouTube research tools."""

from __future__ import annotations

import json
import logging
from typing import Any

from mcp.server.mcpserver import MCPServer

from .analytics import YouTubeResearchService


def _quiet_noisy_loggers() -> None:
    """Keep third-party HTTP loggers at WARNING so MCP stdio stderr stays clean."""
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)


_quiet_noisy_loggers()

mcp = MCPServer(
    "youtube-research",
    instructions=(
        "Self-hosted, local-first YouTube research MCP backed by yt-dlp, youtube-transcript-api, "
        "SponsorBlock, optional YouTube Data API v3, and a local SQLite cache/snapshot store. "
        "All calls are free and local. Proprietary YouTube Studio metrics (audience demographics, "
        "AdSense status, RPM, terminated-channel archive) are returned as null and must never be fabricated."
    ),
)

_service: YouTubeResearchService | None = None


def get_service() -> YouTubeResearchService:
    global _service
    if _service is None:
        _service = YouTubeResearchService()
    return _service


def _dump(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False)


@mcp.tool()
async def get_server_status() -> str:
    """Return local server status, active backends (yt-dlp / YouTube Data API v3 / SponsorBlock), SQLite index counts, and unavailable proprietary fields."""
    return _dump(get_service().get_server_status())


@mcp.tool()
async def get_channel(
    channel_id_or_handle: str,
    max_videos: int = 60,
    inspect_descriptions: int = 3,
) -> str:
    """Fetch a YouTube channel's live stats, long-form videos with computed outlier ratios/z-scores, topics, and description-detected monetization entities.

    Accepts a UC... channel ID, @handle, or channel URL.
    """
    res = await get_service().get_channel(
        channel_id_or_handle,
        max_videos=max(1, min(120, max_videos)),
        inspect_descriptions=max(0, min(10, inspect_descriptions)),
    )
    return _dump(res)


@mcp.tool()
async def get_channel_videos(
    channel_id_or_handle: str,
    max_videos: int = 60,
) -> str:
    """Fetch a channel's stats plus up to 120 long-form videos (newest first) with computed averageViewsRatio, medianViewsRatio, zScore, and isOutlier flags."""
    res = await get_service().get_channel(
        channel_id_or_handle,
        max_videos=max(1, min(120, max_videos)),
        inspect_descriptions=0,
    )
    return _dump(res)


@mcp.tool()
async def get_channel_shorts(
    channel_id_or_handle: str,
    max_videos: int = 40,
) -> str:
    """Fetch a channel's Shorts tab with Shorts-specific average/median views and outlier ratios."""
    res = await get_service().get_channel_shorts(
        channel_id_or_handle,
        max_videos=max(1, min(100, max_videos)),
    )
    return _dump(res)


@mcp.tool()
async def get_video(
    video_id: str,
    include_sponsorblock: bool = True,
) -> str:
    """Fetch full metadata for one YouTube video (title, description, tags, exact publish date, views, likes, comments, audio language, monetization links, and SponsorBlock segments).

    Accepts a bare 11-character ID or any YouTube video/Shorts URL.
    """
    res = await get_service().get_video(video_id, include_sponsorblock=include_sponsorblock)
    return _dump(res)


@mcp.tool()
async def get_video_transcript(
    video_id: str,
    languages: list[str] | None = None,
    max_seconds: int | None = None,
) -> str:
    """Fetch a video's transcript text plus timed events[] (startMs, durationMs, text).

    Pass max_seconds=45 for hook-only analysis to keep responses compact.
    """
    res = await get_service().get_video_transcript(
        video_id, languages=languages, max_seconds=max_seconds
    )
    return _dump(res)


@mcp.tool()
async def get_video_comments(
    video_id: str,
    max_comments: int = 100,
    sort: str = "top",
) -> str:
    """Fetch up to 100 deduped comments for a video with accurate authorIsChannelOwner flags.

    sort: 'top' (default) or 'new'. Gracefully returns commentsDisabled=true when disabled.
    """
    res = await get_service().get_video_comments(
        video_id,
        max_comments=max(1, min(200, max_comments)),
        sort=sort if sort in {"top", "new"} else "top",
    )
    return _dump(res)


@mcp.tool()
async def search_outliers(
    query: list[str] | str | None = None,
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
) -> str:
    """Search YouTube for outlier videos beating their own channel's average views.

    published_at_from: recency token ('week', 'month', 'trimester', 'semester', 'year').
    title_pattern: optional wildcard pattern like 'Why * Failed'.
    sort_by: 'ratio' (default), 'views', or 'date'.
    """
    res = await get_service().search_outliers(
        query=query,
        published_at_from=published_at_from,
        size=max(1, min(50, size)),
        from_offset=max(0, from_offset),
        view_count_from=max(0, view_count_from),
        average_views_ratio_from=average_views_ratio_from,
        average_views_ratio_to=average_views_ratio_to,
        subscribers_count_from=subscribers_count_from,
        subscribers_count_to=subscribers_count_to,
        channel_video_count_to=channel_video_count_to,
        title_pattern=title_pattern,
        exclude_keyword=exclude_keyword,
        language=language,
        video_type=video_type,
        sort_by=sort_by,
    )
    return _dump(res)


@mcp.tool()
async def search_channels(
    query: list[str] | str | None = None,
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
) -> str:
    """Discover and filter YouTube channels by topic, handle, size, median views, and views-to-subscribers ratio.

    Pass query=['@handle'] for a direct handle lookup. sort_by: 'ratio', 'views', 'subscribers', or 'foundAt'.
    """
    res = await get_service().search_channels(
        query=query,
        published_at_from=published_at_from,
        joined_date_from=joined_date_from,
        subscribers_from=subscribers_from,
        subscribers_to=subscribers_to,
        average_views_from=average_views_from,
        median_views_from=median_views_from,
        avg_views_to_subscribers_ratio_from=avg_views_to_subscribers_ratio_from,
        videos_count_from=videos_count_from,
        exclude_niche=exclude_niche,
        language=language,
        sort_by=sort_by,
        size=max(1, min(50, size)),
        from_offset=max(0, from_offset),
    )
    return _dump(res)


@mcp.tool()
async def search_related_channels(
    related_channel_id: str,
    subscribers_from: int | None = None,
    subscribers_to: int | None = None,
    exclude_niche: list[str] | None = None,
    size: int = 20,
    terminated: bool = False,
    monetization_changed: bool = False,
) -> str:
    """Find competitor channels similar by topic to a seed channel ID or @handle.

    Note: terminated=True and monetization_changed=True are not available from public YouTube and return an explicit limitation notice.
    """
    res = await get_service().search_related_channels(
        related_channel_id,
        subscribers_from=subscribers_from,
        subscribers_to=subscribers_to,
        exclude_niche=exclude_niche,
        size=max(1, min(40, size)),
        terminated=terminated,
        monetization_changed=monetization_changed,
    )
    return _dump(res)


@mcp.tool()
async def search_related_outliers(
    video_id: str | None = None,
    related_channel_id: str | None = None,
    title: str | None = None,
    published_at_from: str | None = "trimester",
    average_views_ratio_from: float = 1.5,
    size: int = 20,
) -> str:
    """Find outlier videos similar to a video_id, a related_channel_id's peer set, or a title topic."""
    res = await get_service().search_related_outliers(
        video_id=video_id,
        related_channel_id=related_channel_id,
        title=title,
        published_at_from=published_at_from,
        average_views_ratio_from=average_views_ratio_from,
        size=max(1, min(40, size)),
    )
    return _dump(res)


@mcp.tool()
async def search_sponsors(
    query: list[str] | str | None = None,
    related_channel_id: str | None = None,
    detection_type: str = "sponsored",
    subscribers_from: int | None = None,
    subscribers_to: int | None = None,
    sample_channels: int = 12,
) -> str:
    """Find brands, affiliate programs, products, or services detected in descriptions and SponsorBlock segments across sampled niche channels.

    detection_type: 'sponsored' (default), 'affiliate', 'product', 'services', 'newsletter', 'community', or 'course'.
    """
    res = await get_service().search_sponsors(
        query=query,
        related_channel_id=related_channel_id,
        detection_type=detection_type,
        subscribers_from=subscribers_from,
        subscribers_to=subscribers_to,
        sample_channels=max(1, min(25, sample_channels)),
    )
    return _dump(res)


@mcp.tool()
async def analyze_niche(
    query: list[str] | str | None = None,
    related_channel_id: str | None = None,
    sample_size: int = 20,
    subscribers_from: int = 500,
    language: str | None = None,
    assumed_low_rpm: float | None = None,
) -> str:
    """Analyze a sampled niche cohort: median/p25/p75 views, small-channel vs large-channel reach, newcomers vs established, upload cadence, observed monetization, formula scores, and local snapshot momentum.

    Provide exactly one of query or related_channel_id.
    """
    res = await get_service().analyze_niche(
        query=query,
        related_channel_id=related_channel_id,
        sample_size=max(5, min(40, sample_size)),
        subscribers_from=max(0, subscribers_from),
        language=language,
        assumed_low_rpm=assumed_low_rpm,
    )
    return _dump(res)


@mcp.tool()
async def search_trending_formats(
    query: list[str] | str,
    published_at_from: str = "trimester",
    min_matches: int = 2,
    size: int = 15,
) -> str:
    """Extract recurring title formulas (framework with [SLOTS], wildcard pattern, click triggers, doc/channel counts, avg outlier ratio, and proof examples) from niche outlier videos."""
    res = await get_service().search_trending_formats(
        query=query,
        published_at_from=published_at_from,
        min_matches=max(1, min_matches),
        size=max(1, min(30, size)),
    )
    return _dump(res)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
