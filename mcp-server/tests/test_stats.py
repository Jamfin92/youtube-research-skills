"""Tests for identifier normalization, outlier stats, niche scores, and title formulas."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from youtube_research_mcp.models import (
    matches_exclude_terms,
    normalize_channel_ref,
    parse_video_id,
    recency_cutoff,
)
from youtube_research_mcp.stats import (
    compile_title_pattern,
    compute_channel_metrics,
    compute_niche_formula_scores,
    extract_title_formulas,
    title_pattern_to_query,
)


def test_parse_video_id_variants() -> None:
    assert parse_video_id("dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert parse_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=42s") == "dQw4w9WgXcQ"
    assert parse_video_id("https://youtu.be/dQw4w9WgXcQ?si=abc") == "dQw4w9WgXcQ"
    assert parse_video_id("https://www.youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert parse_video_id("https://www.youtube.com/embed/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    with pytest.raises(ValueError):
        parse_video_id("https://example.com/not-a-video")


def test_normalize_channel_ref() -> None:
    assert normalize_channel_ref("UCX6OQ3DkcsbYNE6H8uQQuVA") == ("id", "UCX6OQ3DkcsbYNE6H8uQQuVA")
    assert normalize_channel_ref("@MrBeast") == ("handle", "@MrBeast")
    assert normalize_channel_ref("https://www.youtube.com/@MrBeast/videos") == ("handle", "@MrBeast")
    assert normalize_channel_ref("https://www.youtube.com/channel/UCX6OQ3DkcsbYNE6H8uQQuVA") == (
        "id",
        "UCX6OQ3DkcsbYNE6H8uQQuVA",
    )


def test_recency_cutoff() -> None:
    now = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
    assert (now - recency_cutoff("month", now=now)).days == 30
    assert (now - recency_cutoff("trimester", now=now)).days == 90
    assert (now - recency_cutoff("semester", now=now)).days == 180
    assert (now - recency_cutoff("year", now=now)).days == 365
    with pytest.raises(ValueError):
        recency_cutoff("decade", now=now)


def test_compute_channel_metrics_identifies_outliers() -> None:
    videos = [
        {"id": "aaaaaaaaaaa", "title": "Normal 1", "viewCount": 10_000, "publishedAt": "2026-12-01T00:00:00+00:00", "durationSeconds": 600},
        {"id": "bbbbbbbbbbb", "title": "Normal 2", "viewCount": 12_000, "publishedAt": "2026-11-20T00:00:00+00:00", "durationSeconds": 700},
        {"id": "ccccccccccc", "title": "Normal 3", "viewCount": 9_000, "publishedAt": "2026-11-10T00:00:00+00:00", "durationSeconds": 650},
        {"id": "ddddddddddd", "title": "Normal 4", "viewCount": 11_000, "publishedAt": "2026-11-01T00:00:00+00:00", "durationSeconds": 650},
        {"id": "eeeeeeeeeee", "title": "Breakout", "viewCount": 108_000, "publishedAt": "2026-10-15T00:00:00+00:00", "durationSeconds": 900},
    ]
    stats, enriched = compute_channel_metrics(videos, subscribers=20_000)
    assert stats["averageViews"] == 30_000
    assert stats["medianViews"] == 11_000
    assert stats["mostViewedVideoViews"] == 108_000
    assert stats["viewsToSubscribersRatio"] == 1.5
    assert stats["positiveOutliersCount"] == 1
    breakout = next(v for v in enriched if v["id"] == "eeeeeeeeeee")
    assert breakout["averageViewsRatio"] == 3.6
    assert breakout["isOutlier"] is True
    assert breakout["zScore"] > 1.5


def test_title_pattern_and_excludes() -> None:
    rx = compile_title_pattern("Why * Failed")
    assert rx.search("Why Blockbuster Failed in 2010")
    assert not rx.search("How Blockbuster Grew")
    assert title_pattern_to_query("Why * Failed") == "Why Failed"
    assert matches_exclude_terms("Chill Lofi Beats", ["lofi", "asmr"]) is True
    assert matches_exclude_terms("Low-Cost Index Funds", ["lofi", "asmr"]) is False


def test_niche_formula_scores() -> None:
    channels = [
        {"channelId": "UC1", "title": "Tiny", "subscribers": 500, "averageViews": 5000, "mostViewedVideoViews": 50_000},
        {"channelId": "UC2", "title": "A", "subscribers": 50_000, "averageViews": 55_000, "mostViewedVideoViews": 800_000},
        {"channelId": "UC3", "title": "B", "subscribers": 100_000, "averageViews": 90_000, "mostViewedVideoViews": 600_000},
    ]
    scores = compute_niche_formula_scores(channels)
    assert scores["eligibleChannelCount"] == 2
    assert scores["marketSize"]["score"] == 70
    assert scores["marketSize"]["band"] == "fair"
    assert scores["unsaturated"]["score"] == 91
    assert scores["unsaturated"]["band"] == "strong"
    assert scores["profitable"]["score"] is None

    with_rpm = compute_niche_formula_scores(channels, assumed_low_rpm=5.0)
    assert with_rpm["profitable"]["score"] == 71
    assert with_rpm["profitable"]["band"] == "strong"


def test_extract_title_formulas() -> None:
    videos = [
        {"id": "v1", "title": "I Tried Dropshipping for 30 Days", "channelId": "c1", "averageViewsRatio": 4.2, "viewCount": 200_000},
        {"id": "v2", "title": "I Tested AI Coding for 7 Days", "channelId": "c2", "averageViewsRatio": 3.1, "viewCount": 90_000},
        {"id": "v3", "title": "Why Electric Boats Failed", "channelId": "c3", "averageViewsRatio": 5.0, "viewCount": 500_000},
        {"id": "v4", "title": "Why Solar Roads Failed", "channelId": "c4", "averageViewsRatio": 2.8, "viewCount": 120_000},
    ]
    formulas = extract_title_formulas(videos, min_matches=2)
    frameworks = {f["framework"] for f in formulas}
    assert "I [ACTION] [TOPIC] for [TIMEFRAME]" in frameworks
    assert "Why [SUBJECT] Failed / Died" in frameworks
