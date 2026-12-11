"""Tests for SQLite persistence and multi-day snapshot momentum."""

from __future__ import annotations

from pathlib import Path

from youtube_research_mcp.storage import ResearchStore


def test_store_upsert_and_momentum(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "test.db")
    store.upsert_channel(
        {
            "channelId": "UC1234567890123456789012",
            "handle": "@testchan",
            "title": "Test Channel",
            "description": "Woodworking tips and furniture builds",
            "subscribers": 25_000,
            "averageViews": 40_000,
            "medianViews": 30_000,
            "viewsToSubscribersRatio": 1.6,
            "topics": ["woodworking", "furniture"],
        }
    )
    ch = store.get_channel("UC1234567890123456789012")
    assert ch is not None
    assert ch["handle"] == "@testchan"
    assert store.stats()["channelsIndexed"] == 1

    # Single snapshot -> no momentum yet
    m1 = store.compute_cohort_snapshot_momentum(["UC1234567890123456789012"])
    assert m1["available"] is False

    # Inject a second historical snapshot manually to verify momentum math
    with store._connect() as conn:
        conn.execute(
            """
            INSERT INTO channel_snapshots (channel_id, captured_at, subscribers, median_views)
            VALUES (?, ?, ?, ?)
            """,
            ("UC1234567890123456789012", "2027-01-15T00:00:00+00:00", 30_000, 45_000),
        )

    m2 = store.compute_cohort_snapshot_momentum(["UC1234567890123456789012"])
    assert m2["available"] is True
    assert m2["medianChangePct"] == 50.0
    assert m2["shareGrowingPct"] == 100.0
