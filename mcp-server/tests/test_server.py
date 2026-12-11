"""Mocked end-to-end tests for all 14 MCP tools and FastMCP registration."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from youtube_research_mcp import server
from youtube_research_mcp.analytics import YouTubeResearchService
from youtube_research_mcp.storage import ResearchStore


class FakeBackend:
    def status(self) -> dict[str, Any]:
        return {
            "ytDlpVersion": "mock",
            "youtubeDataApiConfigured": False,
            "sponsorBlockEnabled": True,
            "mode": "mock",
        }

    async def fetch_channel_with_videos(
        self, channel_ref: str, *, tab: str = "videos", max_videos: int = 60
    ) -> dict[str, Any]:
        is_peer = "PEER" in channel_ref or "@peer" in channel_ref.lower()
        cid = "UCPEER000000000000000001" if is_peer else "UCSEED000000000000000001"
        handle = "@peerchan" if is_peer else "@seedchan"
        title = "Peer Woodworking" if is_peer else "Seed Woodworking"
        videos = [
            {
                "id": f"{'p' if is_peer else 's'}vid000000{i}",
                "title": f"I Tried Woodworking Tools for {i * 7} Days" if i == 1 else f"Why Cheap Saws Failed #{i}",
                "description": "",
                "channelId": cid,
                "channelTitle": title,
                "channelHandle": handle,
                "publishedAt": f"2026-11-{10 + i:02d}T12:00:00+00:00",
                "durationSeconds": 45 if tab == "shorts" else 720,
                "viewCount": 120_000 if i == 1 else 20_000,
                "isShort": tab == "shorts",
                "url": f"https://www.youtube.com/watch?v={'p' if is_peer else 's'}vid000000{i}",
                "thumbnails": {
                    "medium": f"https://i.ytimg.com/vi/{'p' if is_peer else 's'}vid000000{i}/mqdefault.jpg",
                    "high": f"https://i.ytimg.com/vi/{'p' if is_peer else 's'}vid000000{i}/hqdefault.jpg",
                },
            }
            for i in range(1, 5)
        ]
        return {
            "channel": {
                "channelId": cid,
                "handle": handle,
                "title": title,
                "description": "Woodworking builds, tools, and shop projects.",
                "avatarUrl": "https://yt3.googleusercontent.com/mock-avatar",
                "subscribers": 40_000 if is_peer else 50_000,
                "totalViews": 2_000_000,
                "videoCount": 80,
                "joinedDate": "2026-06-01T00:00:00+00:00" if is_peer else "2022-01-01T00:00:00+00:00",
                "url": f"https://www.youtube.com/{handle}",
                "tags": ["woodworking", "tools", "workshop"],
            },
            "videos": videos,
        }

    async def fetch_video(self, video_id_or_url: str, *, include_sponsorblock: bool = True) -> dict[str, Any]:
        return {
            "id": "svid0000001",
            "title": "I Tried Woodworking Tools for 7 Days",
            "description": "Sponsored by AcmeTools: get 20% off at https://acmetools.com/wood\nMy gear: https://amzn.to/abc",
            "tags": ["woodworking", "tools"],
            "categories": ["Howto & Style"],
            "channelId": "UCSEED000000000000000001",
            "channelTitle": "Seed Woodworking",
            "channelHandle": "@seedchan",
            "publishedAt": "2026-11-11T12:00:00+00:00",
            "durationSeconds": 720,
            "viewCount": 120_000,
            "likeCount": 5_000,
            "commentCount": 200,
            "defaultAudioLanguage": "en",
            "isShort": False,
            "isLive": False,
            "url": "https://www.youtube.com/watch?v=svid0000001",
            "thumbnails": {
                "medium": "https://i.ytimg.com/vi/svid0000001/mqdefault.jpg",
                "high": "https://i.ytimg.com/vi/svid0000001/hqdefault.jpg",
            },
            "sponsorBlockSegments": (
                [{"category": "sponsor", "startSeconds": 65.0, "endSeconds": 110.0, "momentUrl": "https://www.youtube.com/watch?v=svid0000001&t=65s"}]
                if include_sponsorblock
                else []
            ),
        }

    async def fetch_transcript(self, video_id_or_url: str, *, languages=None, max_seconds=None) -> dict[str, Any]:
        return {
            "videoId": "svid0000001",
            "url": "https://www.youtube.com/watch?v=svid0000001",
            "available": True,
            "language": "en",
            "isGenerated": False,
            "truncatedToSeconds": max_seconds,
            "eventCount": 1,
            "fullText": "Here is what happened when I tested these tools.",
            "events": [{"startMs": 0, "durationMs": 4000, "text": "Here is what happened when I tested these tools."}],
        }

    async def fetch_comments(self, video_id_or_url: str, *, max_comments=100, sort="top") -> dict[str, Any]:
        return {
            "videoId": "svid0000001",
            "url": "https://www.youtube.com/watch?v=svid0000001",
            "commentsDisabled": False,
            "count": 1,
            "comments": [
                {
                    "id": "c1",
                    "author": "@viewer1",
                    "authorChannelId": "UCVIEWER1",
                    "authorIsChannelOwner": False,
                    "text": "What saw blade did you use?",
                    "likeCount": 42,
                    "publishedAt": "2026-11-12T00:00:00+00:00",
                    "isPinned": False,
                }
            ],
        }

    async def search_videos_raw(
        self,
        query: str,
        *,
        limit=30,
        published_after=None,
        recency=None,
        sort="relevance",
        language=None,
    ) -> list[dict[str, Any]]:
        return [
            {
                "id": "svid0000001",
                "title": "I Tried Woodworking Tools for 7 Days",
                "channelId": "UCSEED000000000000000001",
                "channelTitle": "Seed Woodworking",
                "channelHandle": "@seedchan",
                "publishedAt": "2026-11-11T12:00:00+00:00",
                "durationSeconds": 720,
                "viewCount": 120_000,
                "isShort": False,
                "url": "https://www.youtube.com/watch?v=svid0000001",
                "thumbnails": {"medium": "https://i.ytimg.com/vi/svid0000001/mqdefault.jpg", "high": "https://i.ytimg.com/vi/svid0000001/hqdefault.jpg"},
            },
            {
                "id": "pvid0000001",
                "title": "I Tried Woodworking Tools for 7 Days",
                "channelId": "UCPEER000000000000000001",
                "channelTitle": "Peer Woodworking",
                "channelHandle": "@peerchan",
                "publishedAt": "2026-11-11T12:00:00+00:00",
                "durationSeconds": 720,
                "viewCount": 120_000,
                "isShort": False,
                "url": "https://www.youtube.com/watch?v=pvid0000001",
                "thumbnails": {"medium": "https://i.ytimg.com/vi/pvid0000001/mqdefault.jpg", "high": "https://i.ytimg.com/vi/pvid0000001/hqdefault.jpg"},
            },
        ]


@pytest.mark.asyncio
async def test_all_mcp_tools_registered() -> None:
    tools = await server.mcp.list_tools()
    names = {t.name for t in tools}
    expected = {
        "get_server_status",
        "get_channel",
        "get_channel_videos",
        "get_channel_shorts",
        "get_video",
        "get_video_transcript",
        "get_video_comments",
        "search_outliers",
        "search_channels",
        "search_related_channels",
        "search_related_outliers",
        "search_sponsors",
        "analyze_niche",
        "search_trending_formats",
    }
    assert expected.issubset(names)


@pytest.mark.asyncio
async def test_service_end_to_end_workflows(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    svc = YouTubeResearchService(backend=FakeBackend(), store=ResearchStore(tmp_path / "e2e.db"))
    monkeypatch.setattr(server, "_service", svc)

    status = json.loads(await server.get_server_status())
    assert status["billing"] == "free_self_hosted"

    ch = json.loads(await server.get_channel("@seedchan"))
    assert ch["channel"]["channelId"] == "UCSEED000000000000000001"
    assert ch["channel"]["positiveOutliersCount"] == 1
    assert ch["channel"]["monetization"]["sponsored"] is True

    shorts = json.loads(await server.get_channel_shorts("@seedchan"))
    assert len(shorts["shorts"]) == 4

    vid = json.loads(await server.get_video("svid0000001"))
    assert vid["averageViewsRatio"] == 2.67

    tr = json.loads(await server.get_video_transcript("svid0000001", max_seconds=45))
    assert tr["available"] is True

    cm = json.loads(await server.get_video_comments("svid0000001"))
    assert cm["count"] == 1

    outliers = json.loads(await server.search_outliers(query=["woodworking"], average_views_ratio_from=2.0))
    assert outliers["totalMatched"] == 2
    assert outliers["hits"][0]["averageViewsRatio"] >= 2.0

    channels = json.loads(await server.search_channels(query=["woodworking"]))
    assert channels["totalMatched"] == 2

    rel = json.loads(await server.search_related_channels("UCSEED000000000000000001"))
    assert rel["totalMatched"] == 1
    assert rel["hits"][0]["channelId"] == "UCPEER000000000000000001"

    term = json.loads(await server.search_related_channels("UCSEED000000000000000001", terminated=True))
    assert term["unavailable"] is True

    rel_out = json.loads(await server.search_related_outliers(related_channel_id="UCSEED000000000000000001"))
    assert rel_out["totalMatched"] >= 1

    sponsors = json.loads(await server.search_sponsors(query=["woodworking"], detection_type="sponsored"))
    assert sponsors["brandsFound"] >= 1
    assert sponsors["brands"][0]["domain"] == "acmetools.com"

    niche = json.loads(await server.analyze_niche(query=["woodworking"]))
    assert niche["sample"]["channelCount"] == 2
    assert niche["formulaScores"]["eligibleChannelCount"] == 2

    formats = json.loads(await server.search_trending_formats(query=["woodworking"], min_matches=2))
    assert formats["formulasFound"] >= 1


@pytest.mark.asyncio
async def test_stdio_mcp_protocol_handshake(tmp_path: Path) -> None:
    """Spawn the real MCP server over stdio and verify initialize, tools/list, and get_server_status."""
    import os
    import sys
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = dict(os.environ)
    env["YT_RESEARCH_DB_PATH"] = str(tmp_path / "stdio-test.db")
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "youtube_research_mcp.server"],
        env=env,
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools_res = await session.list_tools()
            tool_names = {t.name for t in tools_res.tools}
            assert "get_server_status" in tool_names
            assert "search_outliers" in tool_names
            assert len(tool_names) == 14

            call_res = await session.call_tool("get_server_status", {})
            assert call_res.content
            payload = json.loads(call_res.content[0].text)
            assert payload["server"] == "youtube-research-mcp"
            assert payload["billing"] == "free_self_hosted"

