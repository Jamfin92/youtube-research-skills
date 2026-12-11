"""Unit tests for boundary HTML/XML parsers, backend enrichment, and logging config."""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from youtube_research_mcp import backends as backends_mod
from youtube_research_mcp import server as server_mod
from youtube_research_mcp.analytics import YouTubeResearchService
from youtube_research_mcp.backends import YouTubeBackend
from youtube_research_mcp.models import (
    parse_about_page_metadata,
    parse_abbreviated_count,
    parse_joined_date,
    parse_rss_feed,
    youtube_search_url,
)
from youtube_research_mcp.storage import ResearchStore


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("8.83M subscribers", 8_830_000),
        ("253 videos", 253),
        ("809,078,187 views", 809_078_187),
        ("1.2K", 1_200),
        ("12,345", 12_345),
        ("1.5B views", 1_500_000_000),
        ("0 views", 0),
        ("1.25k subscribers", 1_250),
        ("100 months", 100),
        (None, None),
        ("", None),
        ("   ", None),
        ("No views", None),
    ],
)
def test_parse_abbreviated_count(raw: str | None, expected: int | None) -> None:
    assert parse_abbreviated_count(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Joined Mar 3, 2015", "2015-03-03T00:00:00+00:00"),
        ("Mar 3, 2015", "2015-03-03T00:00:00+00:00"),
        ("Joined March 3, 2015", "2015-03-03T00:00:00+00:00"),
        ("Joined Sept 12, 2020", "2020-09-12T00:00:00+00:00"),
        ("Joined 3 Mar 2015", "2015-03-03T00:00:00+00:00"),
        ("2015-03-03", "2015-03-03T00:00:00+00:00"),
        (None, None),
        ("", None),
        ("Joined sometime ago", None),
    ],
)
def test_parse_joined_date(raw: str | None, expected: str | None) -> None:
    assert parse_joined_date(raw) == expected


def test_parse_about_page_metadata_modern() -> None:
    html = """
    <html><script>
    var ytInitialData = {
      "onResponseReceivedEndpoints": [{
        "showEngagementPanelEndpoint": {
          "aboutChannelViewModel": {
            "subscriberCountText": "8.83M subscribers",
            "videoCountText": "253 videos",
            "viewCountText": "809,078,187 views",
            "joinedDateText": {"content": "Joined Mar 3, 2015", "styleRuns": []},
            "country": "United States"
          }
        }
      }]
    };
    </script></html>
    """
    meta = parse_about_page_metadata(html)
    assert meta == {
        "subscribers": 8_830_000,
        "videoCount": 253,
        "totalViews": 809_078_187,
        "joinedDate": "2015-03-03T00:00:00+00:00",
        "country": "United States",
    }


def test_parse_about_page_metadata_does_not_leak_unrelated_country_or_video_views() -> None:
    html = """
    <script>
    var ytcfg = {"country": "ZZ"};
    var ytInitialData = {
      "videoRenderer": {"viewCountText": {"simpleText": "123 views"}},
      "aboutChannelViewModel": {
        "subscriberCountText": "42.5K subscribers",
        "videoCountText": "18 videos",
        "joinedDateText": {"content": "Joined Jan 10, 2024"}
      }
    };
    </script>
    """
    meta = parse_about_page_metadata(html)
    assert meta == {
        "subscribers": 42_500,
        "videoCount": 18,
        "joinedDate": "2024-01-10T00:00:00+00:00",
    }
    assert "country" not in meta
    assert "totalViews" not in meta


def test_parse_about_page_metadata_legacy_simpletext_and_runs() -> None:
    html = """
    <script>
    var ytInitialData = {
      "header": {
        "c4TabbedHeaderRenderer": {
          "subscriberCountText": {"simpleText": "1.2M subscribers"}
        }
      },
      "contents": {
        "channelAboutFullMetadataRenderer": {
          "viewCountText": {"simpleText": "54,321,000 views"},
          "joinedDateText": {"runs": [{"text": "Joined "}, {"text": "Aug 14, 2018"}]},
          "videoCountText": {"runs": [{"text": "99"}, {"text": " videos"}]},
          "country": {"simpleText": "Canada"}
        }
      }
    };
    </script>
    """
    meta = parse_about_page_metadata(html)
    assert meta == {
        "subscribers": 1_200_000,
        "videoCount": 99,
        "totalViews": 54_321_000,
        "joinedDate": "2018-08-14T00:00:00+00:00",
        "country": "Canada",
    }


def test_parse_about_page_metadata_empty_and_invalid() -> None:
    assert parse_about_page_metadata("") == {}
    assert parse_about_page_metadata("<html><body>Nothing here</body></html>") == {}


def test_parse_rss_feed_extracts_dates_and_views() -> None:
    xml = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns:media="http://search.yahoo.com/mrss/">
      <entry>
        <yt:videoId>aircAruvnKk</yt:videoId>
        <published>2017-10-05T15:52:47+00:00</published>
        <media:group>
          <media:community>
            <media:statistics views="19876543"/>
          </media:community>
        </media:group>
      </entry>
      <entry>
        <yt:videoId>shortVid001</yt:videoId>
        <published>2026-12-01T10:00:00+00:00</published>
        <media:group>
          <media:community>
            <media:statistics views="0"/>
          </media:community>
        </media:group>
      </entry>
      <entry>
        <yt:videoId>dateOnly001</yt:videoId>
        <published>2026-11-20T08:30:00+00:00</published>
      </entry>
    </feed>
    """
    parsed = parse_rss_feed(xml)
    assert parsed == {
        "aircAruvnKk": {
            "publishedAt": "2017-10-05T15:52:47+00:00",
            "viewCount": 19_876_543,
        },
        "shortVid001": {
            "publishedAt": "2026-12-01T10:00:00+00:00",
            "viewCount": 0,
        },
        "dateOnly001": {
            "publishedAt": "2026-11-20T08:30:00+00:00",
        },
    }
    assert parse_rss_feed("") == {}


@pytest.mark.asyncio
async def test_backend_reuses_http_client_and_closes_cleanly() -> None:
    backend = YouTubeBackend(api_key="")
    c1 = backend._get_http_client()
    c2 = backend._get_http_client()
    assert c1 is c2
    await backend.aclose()
    assert c1.is_closed
    c3 = backend._get_http_client()
    assert c3 is not c1
    await backend.aclose()


@pytest.mark.asyncio
async def test_backend_channel_enrichment_merges_about_and_rss(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_extract(url: str, opts: dict[str, Any]) -> dict[str, Any]:
        return {
            "channel_id": "UCYO_jab_esuFRV4b17AJtAw",
            "uploader_id": "@3blue1brown",
            "channel": "3Blue1Brown",
            "channel_follower_count": None,
            "playlist_count": 15,
            "entries": [
                {"id": "vid00000001", "title": "Video 1", "view_count": 500_000, "duration": 900},
                {"id": "vid00000002", "title": "Video 2", "view_count": None, "duration": 800},
            ],
        }

    monkeypatch.setattr(backends_mod, "_yt_dlp_extract", fake_extract)
    backend = YouTubeBackend(api_key="")

    async def fake_about(cid: str) -> dict[str, Any]:
        return {
            "subscribers": 8_830_000,
            "videoCount": 253,
            "totalViews": 809_078_187,
            "joinedDate": "2015-03-03T00:00:00+00:00",
            "country": "United States",
        }

    async def fake_rss(cid: str) -> dict[str, Any]:
        return {
            "vid00000001": {"publishedAt": "2026-12-01T00:00:00+00:00", "viewCount": 510_000},
            "vid00000002": {"publishedAt": "2026-11-15T00:00:00+00:00", "viewCount": 420_000},
        }

    monkeypatch.setattr(backend, "_fetch_channel_about_meta", fake_about)
    monkeypatch.setattr(backend, "_fetch_rss_entries", fake_rss)

    res = await backend.fetch_channel_with_videos("@3blue1brown", tab="videos", max_videos=15)
    ch = res["channel"]
    assert ch["subscribers"] == 8_830_000
    assert ch["videoCount"] == 253
    assert ch["totalViews"] == 809_078_187
    assert ch["joinedDate"] == "2015-03-03T00:00:00+00:00"
    assert ch["country"] == "United States"

    vids = {v["id"]: v for v in res["videos"]}
    assert vids["vid00000001"]["publishedAt"] == "2026-12-01T00:00:00+00:00"
    assert vids["vid00000001"]["viewCount"] == 500_000
    assert vids["vid00000002"]["publishedAt"] == "2026-11-15T00:00:00+00:00"
    assert vids["vid00000002"]["viewCount"] == 420_000


@pytest.mark.asyncio
async def test_backend_shorts_fallback_hydrates_up_to_five_when_rss_misses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_extract(url: str, opts: dict[str, Any]) -> dict[str, Any]:
        return {
            "channel_id": "UCYO_jab_esuFRV4b17AJtAw",
            "uploader_id": "@3blue1brown",
            "channel": "3Blue1Brown",
            "channel_follower_count": 8_830_000,
            "entries": [
                {"id": f"short00000{i}", "title": f"Short {i}", "view_count": None}
                for i in range(7)
            ],
        }

    monkeypatch.setattr(backends_mod, "_yt_dlp_extract", fake_extract)
    backend = YouTubeBackend(api_key="")

    async def fake_about(cid: str) -> dict[str, Any]:
        return {"videoCount": 253, "totalViews": 809_078_187, "joinedDate": "2015-03-03T00:00:00+00:00"}

    async def fake_rss(cid: str) -> dict[str, Any]:
        return {"longform001": {"publishedAt": "2026-12-01T00:00:00+00:00", "viewCount": 1_000_000}}

    hydrated_calls: list[tuple[str, bool]] = []

    async def fake_fetch_video(vid: str, *, include_sponsorblock: bool = True) -> dict[str, Any]:
        hydrated_calls.append((vid, include_sponsorblock))
        return {
            "id": vid,
            "viewCount": 250_000,
            "publishedAt": "2026-10-01T00:00:00+00:00",
            "durationSeconds": 42,
            "likeCount": 10_000,
            "commentCount": 300,
        }

    monkeypatch.setattr(backend, "_fetch_channel_about_meta", fake_about)
    monkeypatch.setattr(backend, "_fetch_rss_entries", fake_rss)
    monkeypatch.setattr(backend, "fetch_video", fake_fetch_video)

    res = await backend.fetch_channel_with_videos("@3blue1brown", tab="shorts", max_videos=10)
    assert len(hydrated_calls) == 5
    assert all(sb is False for _, sb in hydrated_calls)
    views = [v["viewCount"] for v in res["videos"]]
    assert views[:5] == [250_000] * 5
    assert views[5:] == [None, None]


@pytest.mark.asyncio
async def test_get_channel_recovers_subscribers_from_video_detail_and_persists_country(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "legacy.db"
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE channels (
                channel_id TEXT PRIMARY KEY,
                handle TEXT,
                title TEXT,
                description TEXT,
                avatar_url TEXT,
                subscribers INTEGER,
                total_views INTEGER,
                video_count INTEGER,
                joined_date TEXT,
                average_views INTEGER,
                median_views INTEGER,
                p25_views INTEGER,
                p75_views INTEGER,
                most_viewed_video_views INTEGER,
                views_to_subscribers_ratio REAL,
                variation_coefficient REAL,
                positive_outliers_count INTEGER,
                uploads_per_month REAL,
                average_duration_seconds INTEGER,
                topics_json TEXT,
                monetization_json TEXT,
                first_found_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )

    class SubRecoveryBackend:
        async def fetch_channel_with_videos(
            self, channel_ref: str, *, tab: str = "videos", max_videos: int = 60
        ) -> dict[str, Any]:
            return {
                "channel": {
                    "channelId": "UCRECOVER00000000000001",
                    "handle": "@recover",
                    "title": "Recover Test",
                    "description": "Testing subscriber fallback",
                    "subscribers": None,
                    "totalViews": 500_000,
                    "videoCount": 20,
                    "joinedDate": "2020-01-01T00:00:00+00:00",
                    "country": "United Kingdom",
                    "url": "https://www.youtube.com/@recover",
                    "tags": [],
                },
                "videos": [
                    {
                        "id": "recvid00001",
                        "title": "Test Video 1",
                        "channelId": "UCRECOVER00000000000001",
                        "viewCount": 100_000,
                        "publishedAt": "2026-12-01T00:00:00+00:00",
                        "durationSeconds": 600,
                    }
                ],
            }

        async def fetch_video(
            self, video_id_or_url: str, *, include_sponsorblock: bool = True
        ) -> dict[str, Any]:
            return {
                "id": "recvid00001",
                "description": "Video description",
                "channelSubscribers": 50_000,
                "publishedAt": "2026-12-01T00:00:00+00:00",
                "viewCount": 100_000,
                "likeCount": 4_000,
                "commentCount": 150,
                "tags": ["math"],
                "defaultAudioLanguage": "en",
                "sponsorBlockSegments": [],
            }

    store = ResearchStore(db_path)
    svc = YouTubeResearchService(backend=SubRecoveryBackend(), store=store)
    res = await svc.get_channel("@recover", inspect_descriptions=1)
    assert res["channel"]["subscribers"] == 50_000
    assert res["channel"]["viewsToSubscribersRatio"] == 2.0
    assert res["channel"]["country"] == "United Kingdom"

    stored = store.get_channel("UCRECOVER00000000000001")
    assert stored is not None
    assert stored["subscribers"] == 50_000
    assert stored["country"] == "United Kingdom"


def test_server_quiets_noisy_http_loggers() -> None:
    server_mod._quiet_noisy_loggers()
    assert logging.getLogger("httpx").level == logging.WARNING
    assert logging.getLogger("httpcore").level == logging.WARNING


@pytest.mark.parametrize(
    ("query", "recency", "expected"),
    [
        (
            "woodworking tools",
            "week",
            "https://www.youtube.com/results?search_query=woodworking+tools&sp=EgIIAw%3D%3D",
        ),
        (
            "AI agents",
            " Month ",
            "https://www.youtube.com/results?search_query=AI+agents&sp=EgIIBA%3D%3D",
        ),
        (
            "home gym",
            "trimester",
            "https://www.youtube.com/results?search_query=home+gym&sp=EgIIBQ%3D%3D",
        ),
        (
            "home gym",
            "semester",
            "https://www.youtube.com/results?search_query=home+gym&sp=EgIIBQ%3D%3D",
        ),
        (
            "home gym",
            "year",
            "https://www.youtube.com/results?search_query=home+gym&sp=EgIIBQ%3D%3D",
        ),
        ("home gym", None, None),
        ("home gym", "", None),
        ("home gym", "2026-01-01", None),
        ("   ", "week", None),
    ],
)
def test_youtube_search_url(query: str, recency: str | None, expected: str | None) -> None:
    assert youtube_search_url(query, recency=recency) == expected


@pytest.mark.asyncio
async def test_search_videos_raw_retries_empty_and_falls_back_from_recency_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, dict[str, Any]]] = []
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    responses = [
        {"entries": []},
        {
            "entries": [
                {
                    "id": "retryHit001",
                    "title": "Recovered on retry",
                    "channel_id": "UCRETRY00000000000000001",
                    "channel": "Retry Channel",
                    "view_count": 50_000,
                    "duration": 600,
                }
            ]
        },
    ]

    def fake_extract(url: str, opts: dict[str, Any]) -> dict[str, Any]:
        calls.append((url, dict(opts)))
        return responses.pop(0)

    monkeypatch.setattr(backends_mod, "_yt_dlp_extract", fake_extract)
    backend = YouTubeBackend(api_key="")
    hits = await backend.search_videos_raw("python tips", limit=15, recency="month")

    assert len(hits) == 1
    assert hits[0]["id"] == "retryHit001"
    assert sleeps == [0.5]
    expected_url = "https://www.youtube.com/results?search_query=python+tips&sp=EgIIBA%3D%3D"
    assert calls == [
        (expected_url, {"extract_flat": "in_playlist", "playlistend": 15}),
        (expected_url, {"extract_flat": "in_playlist", "playlistend": 15}),
    ]

    async def empty_html(*args: Any, **kwargs: Any) -> list[dict[str, Any]]:
        return []

    monkeypatch.setattr(backend, "_fetch_search_results_html", empty_html)
    calls.clear()
    sleeps.clear()
    responses.extend(
        [
            {"entries": []},
            {"entries": []},
            {
                "entries": [
                    {
                        "id": "fallback001",
                        "title": "Recovered via ytsearch fallback",
                        "channel_id": "UCFALL000000000000000001",
                        "channel": "Fallback Channel",
                        "view_count": 80_000,
                        "duration": 700,
                    }
                ]
            },
        ]
    )
    hits_fb = await backend.search_videos_raw("python tips", limit=12, recency="trimester")

    assert len(hits_fb) == 1
    assert hits_fb[0]["id"] == "fallback001"
    assert sleeps == [0.5]
    expected_trimester_url = "https://www.youtube.com/results?search_query=python+tips&sp=EgIIBQ%3D%3D"
    assert calls == [
        (expected_trimester_url, {"extract_flat": "in_playlist", "playlistend": 12}),
        (expected_trimester_url, {"extract_flat": "in_playlist", "playlistend": 12}),
        ("ytsearch12:python tips", {"extract_flat": "in_playlist"}),
    ]

    async def recovered_html(q: str, *, recency: str | None = None, limit: int = 30) -> list[dict[str, Any]]:
        return [
            {
                "id": "htmlfb00001",
                "title": "Recovered via HTML results",
                "channelId": "UCHTMLFB0000000000000001",
                "channelTitle": "HTML Fallback Channel",
                "viewCount": 40_000,
                "durationSeconds": 500,
                "isShort": False,
                "publishedAt": "2026-10-01T00:00:00+00:00",
                "url": "https://www.youtube.com/watch?v=htmlfb00001",
                "thumbnails": {
                    "medium": "https://i.ytimg.com/vi/htmlfb00001/mqdefault.jpg",
                    "high": "https://i.ytimg.com/vi/htmlfb00001/hqdefault.jpg",
                },
            }
        ]

    monkeypatch.setattr(backend, "_fetch_search_results_html", recovered_html)
    calls.clear()
    sleeps.clear()
    responses.extend([{"entries": []}, {"entries": []}])
    hits_url_fb = await backend.search_videos_raw("python tips", limit=10, sort="date")

    assert len(hits_url_fb) == 1
    assert hits_url_fb[0]["id"] == "htmlfb00001"
    assert sleeps == [0.5]
    assert calls == [
        ("ytsearchdate10:python tips", {"extract_flat": "in_playlist"}),
        ("ytsearchdate10:python tips", {"extract_flat": "in_playlist"}),
    ]


def test_parse_search_results_html_extracts_renderers() -> None:
    from datetime import datetime, timezone
    from youtube_research_mcp.models import (
        parse_duration_text,
        parse_relative_time_text,
        parse_search_results_html,
    )

    assert parse_duration_text("8:18") == 498
    assert parse_duration_text("1:02:03") == 3723
    assert parse_duration_text("LIVE") is None

    now = datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc)
    assert parse_relative_time_text("3mo ago", now=now) == "2026-09-12T12:00:00+00:00"
    assert parse_relative_time_text("2 weeks ago", now=now) == "2026-11-27T12:00:00+00:00"

    html = (
        '<html><script>var ytInitialData = {"contents":{"a":[{"videoRenderer":{'
        '"videoId":"3gpiRW-cxmk",'
        '"title":{"runs":[{"text":"How to teach yourself Python"}]},'
        '"ownerText":{"runs":[{"text":"dzuma","navigationEndpoint":{"browseEndpoint":'
        '{"browseId":"UCEw4uCLX_bDB2LBU4MaKx2g","canonicalBaseUrl":"/@dzuma"}}}]},'
        '"viewCountText":{"simpleText":"49,697 views"},'
        '"lengthText":{"simpleText":"8:18"},'
        '"publishedTimeText":{"simpleText":"3mo ago"}'
        '}}]}};</script></html>'
    )
    hits = parse_search_results_html(html, limit=10, now=now)
    assert len(hits) == 1
    assert hits[0]["id"] == "3gpiRW-cxmk"
    assert hits[0]["channelId"] == "UCEw4uCLX_bDB2LBU4MaKx2g"
    assert hits[0]["channelHandle"] == "@dzuma"
    assert hits[0]["viewCount"] == 49697
    assert hits[0]["durationSeconds"] == 498
    assert hits[0]["publishedAt"] == "2026-09-12T12:00:00+00:00"


@pytest.mark.asyncio
async def test_search_outliers_hydrates_published_at_and_enforces_cutoff(tmp_path: Path) -> None:
    now = datetime.now(timezone.utc)
    recent_iso = (now - timedelta(days=5)).isoformat()
    old_iso = (now - timedelta(days=200)).isoformat()
    seen_recencies: list[str | None] = []

    class OutlierRecencyBackend:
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
            seen_recencies.append(recency)
            return [
                {
                    "id": "recentVid01",
                    "title": "Recent Woodworking Outlier",
                    "channelId": "UCOUTLIER00000000000001",
                    "channelTitle": "Wood Lab",
                    "channelHandle": "@woodlab",
                    "publishedAt": None,
                    "durationSeconds": 600,
                    "viewCount": 200_000,
                    "isShort": False,
                    "url": "https://www.youtube.com/watch?v=recentVid01",
                    "thumbnails": {},
                },
                {
                    "id": "oldVideo001",
                    "title": "Old Woodworking Outlier",
                    "channelId": "UCOUTLIER00000000000001",
                    "channelTitle": "Wood Lab",
                    "channelHandle": "@woodlab",
                    "publishedAt": None,
                    "durationSeconds": 600,
                    "viewCount": 250_000,
                    "isShort": False,
                    "url": "https://www.youtube.com/watch?v=oldVideo001",
                    "thumbnails": {},
                },
            ]

        async def fetch_channel_with_videos(
            self, channel_ref: str, *, tab: str = "videos", max_videos: int = 60
        ) -> dict[str, Any]:
            return {
                "channel": {
                    "channelId": "UCOUTLIER00000000000001",
                    "handle": "@woodlab",
                    "title": "Wood Lab",
                    "description": "Woodworking experiments",
                    "subscribers": 50_000,
                    "totalViews": 3_000_000,
                    "videoCount": 40,
                    "joinedDate": "2020-01-01T00:00:00+00:00",
                    "country": "United States",
                    "url": "https://www.youtube.com/@woodlab",
                    "tags": ["woodworking"],
                },
                "videos": [
                    {
                        "id": "recentVid01",
                        "title": "Recent Woodworking Outlier",
                        "channelId": "UCOUTLIER00000000000001",
                        "publishedAt": recent_iso,
                        "durationSeconds": 600,
                        "viewCount": 200_000,
                        "isShort": False,
                    },
                    {
                        "id": "oldVideo001",
                        "title": "Old Woodworking Outlier",
                        "channelId": "UCOUTLIER00000000000001",
                        "publishedAt": old_iso,
                        "durationSeconds": 600,
                        "viewCount": 250_000,
                        "isShort": False,
                    },
                    {
                        "id": "baseVid0001",
                        "title": "Baseline Video 1",
                        "channelId": "UCOUTLIER00000000000001",
                        "publishedAt": recent_iso,
                        "durationSeconds": 600,
                        "viewCount": 20_000,
                        "isShort": False,
                    },
                    {
                        "id": "baseVid0002",
                        "title": "Baseline Video 2",
                        "channelId": "UCOUTLIER00000000000001",
                        "publishedAt": recent_iso,
                        "durationSeconds": 600,
                        "viewCount": 20_000,
                        "isShort": False,
                    },
                    {
                        "id": "baseVid0003",
                        "title": "Baseline Video 3",
                        "channelId": "UCOUTLIER00000000000001",
                        "publishedAt": recent_iso,
                        "durationSeconds": 600,
                        "viewCount": 10_000,
                        "isShort": False,
                    },
                ],
            }

    store = ResearchStore(tmp_path / "outliers.db")
    svc = YouTubeResearchService(backend=OutlierRecencyBackend(), store=store)
    res = await svc.search_outliers(
        query=["woodworking"],
        published_at_from="month",
        view_count_from=1000,
        average_views_ratio_from=1.5,
    )

    assert seen_recencies == ["month"]
    assert res["totalMatched"] == 1
    assert len(res["hits"]) == 1
    assert res["hits"][0]["id"] == "recentVid01"
    assert res["hits"][0]["publishedAt"] == recent_iso


@pytest.mark.asyncio
async def test_search_sponsors_skips_redundant_video_fetches(tmp_path: Path) -> None:
    fetch_video_calls: list[str] = []

    class SponsorBackend:
        async def fetch_channel_with_videos(
            self, channel_ref: str, *, tab: str = "videos", max_videos: int = 60
        ) -> dict[str, Any]:
            return {
                "channel": {
                    "channelId": "UCSPONSOR00000000000001",
                    "handle": "@sponsortest",
                    "title": "Sponsor Test",
                    "description": "Testing sponsor dedupe",
                    "subscribers": 30_000,
                    "totalViews": 1_000_000,
                    "videoCount": 10,
                    "joinedDate": "2022-01-01T00:00:00+00:00",
                    "url": "https://www.youtube.com/@sponsortest",
                    "tags": ["woodworking"],
                },
                "videos": [
                    {
                        "id": "sponvid0001",
                        "title": "Video 1",
                        "channelId": "UCSPONSOR00000000000001",
                        "publishedAt": "2026-12-01T00:00:00+00:00",
                        "durationSeconds": 600,
                        "viewCount": 40_000,
                        "isShort": False,
                    },
                    {
                        "id": "sponvid0002",
                        "title": "Video 2",
                        "channelId": "UCSPONSOR00000000000001",
                        "publishedAt": "2026-11-28T00:00:00+00:00",
                        "durationSeconds": 600,
                        "viewCount": 35_000,
                        "isShort": False,
                    },
                ],
            }

        async def fetch_video(
            self, video_id_or_url: str, *, include_sponsorblock: bool = True
        ) -> dict[str, Any]:
            fetch_video_calls.append(video_id_or_url)
            return {
                "id": video_id_or_url,
                "title": f"Title {video_id_or_url}",
                "description": "Sponsored by BrightTools: https://brighttools.io/deal",
                "channelId": "UCSPONSOR00000000000001",
                "publishedAt": "2026-12-01T00:00:00+00:00",
                "viewCount": 40_000,
                "url": f"https://www.youtube.com/watch?v={video_id_or_url}",
                "sponsorBlockSegments": [
                    {
                        "category": "sponsor",
                        "startSeconds": 30.0,
                        "endSeconds": 75.0,
                        "momentUrl": f"https://www.youtube.com/watch?v={video_id_or_url}&t=30s",
                    }
                ],
            }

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
            return [
                {
                    "id": "sponvid0001",
                    "title": "Video 1",
                    "channelId": "UCSPONSOR00000000000001",
                    "viewCount": 40_000,
                }
            ]

    store = ResearchStore(tmp_path / "sponsors.db")
    svc = YouTubeResearchService(backend=SponsorBackend(), store=store)

    # Pre-populate channel without cached videos so search_sponsors hydrates via get_channel
    store.upsert_channel(
        {
            "channelId": "UCSPONSOR00000000000001",
            "handle": "@sponsortest",
            "title": "Sponsor Test",
            "description": "woodworking tools",
            "subscribers": 30_000,
            "averageViews": 35_000,
            "medianViews": 35_000,
            "topics": ["woodworking"],
        }
    )

    res1 = await svc.search_sponsors(query=["woodworking"], videos_per_channel=2)
    assert res1["brandsFound"] == 1
    assert res1["brands"][0]["domain"] == "brighttools.io"
    assert fetch_video_calls == ["sponvid0001", "sponvid0002"]

    # Second run reuses hydrated descriptions from SQLite without re-fetching any video
    fetch_video_calls.clear()
    res2 = await svc.search_sponsors(query=["woodworking"], videos_per_channel=2)
    assert res2["brandsFound"] == 1
    assert fetch_video_calls == []


@pytest.mark.asyncio
async def test_fetch_search_results_html_sends_headers_and_parses_response() -> None:
    import httpx

    seen_requests: list[httpx.Request] = []
    html = (
        '<html><script>var ytInitialData = {"contents":{"a":[{"videoRenderer":{'
        '"videoId":"htmlMock001",'
        '"title":{"runs":[{"text":"Mock HTML Result"}]},'
        '"ownerText":{"runs":[{"text":"Mock Chan","navigationEndpoint":{"browseEndpoint":'
        '{"browseId":"UCMOCK000000000000000001","canonicalBaseUrl":"/@mockchan"}}}]},'
        '"viewCountText":{"simpleText":"12,345 views"},'
        '"lengthText":{"simpleText":"9:15"},'
        '"publishedTimeText":{"simpleText":"2 weeks ago"}'
        '}}]}};</script></html>'
    )

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        return httpx.Response(200, text=html)

    backend = YouTubeBackend(api_key="")
    backend._http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    try:
        hits = await backend._fetch_search_results_html("python tips", recency="month", limit=10)
    finally:
        await backend.aclose()

    assert len(seen_requests) == 1
    assert str(seen_requests[0].url) == "https://www.youtube.com/results?search_query=python+tips&sp=EgIIBA%3D%3D"
    assert "Accept-Language" in seen_requests[0].headers
    assert len(hits) == 1
    assert hits[0]["id"] == "htmlMock001"
    assert hits[0]["viewCount"] == 12345
    assert hits[0]["durationSeconds"] == 555
