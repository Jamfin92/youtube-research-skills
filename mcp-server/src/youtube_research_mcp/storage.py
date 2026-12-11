"""Local SQLite research index, cache, and historical snapshot store."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def default_db_path() -> Path:
    env_path = os.environ.get("YT_RESEARCH_DB_PATH")
    if env_path:
        return Path(env_path).expanduser()
    xdg_data = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg_data).expanduser() if xdg_data else Path.home() / ".local" / "share"
    return base / "youtube-research-mcp" / "index.db"


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS channels (
    channel_id TEXT PRIMARY KEY,
    handle TEXT,
    title TEXT,
    description TEXT,
    avatar_url TEXT,
    subscribers INTEGER,
    total_views INTEGER,
    video_count INTEGER,
    joined_date TEXT,
    country TEXT,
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
);

CREATE TABLE IF NOT EXISTS videos (
    video_id TEXT PRIMARY KEY,
    channel_id TEXT,
    channel_title TEXT,
    channel_handle TEXT,
    title TEXT,
    description TEXT,
    tags_json TEXT,
    published_at TEXT,
    duration_seconds INTEGER,
    view_count INTEGER,
    like_count INTEGER,
    comment_count INTEGER,
    is_short INTEGER DEFAULT 0,
    default_audio_language TEXT,
    average_views_ratio REAL,
    median_views_ratio REAL,
    z_score REAL,
    is_outlier INTEGER DEFAULT 0,
    sponsorblock_json TEXT,
    monetization_json TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS channel_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id TEXT NOT NULL,
    captured_at TEXT NOT NULL,
    subscribers INTEGER,
    total_views INTEGER,
    average_views INTEGER,
    median_views INTEGER,
    video_count INTEGER
);

CREATE INDEX IF NOT EXISTS idx_videos_channel ON videos(channel_id);
CREATE INDEX IF NOT EXISTS idx_videos_published ON videos(published_at);
CREATE INDEX IF NOT EXISTS idx_videos_ratio ON videos(average_views_ratio);
CREATE INDEX IF NOT EXISTS idx_snapshots_channel_date ON channel_snapshots(channel_id, captured_at);
"""


class ResearchStore:
    """SQLite-backed local cache and historical snapshot database."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
            cols = {row["name"] for row in conn.execute("PRAGMA table_info(channels)").fetchall()}
            if "country" not in cols:
                conn.execute("ALTER TABLE channels ADD COLUMN country TEXT")

    def upsert_channel(self, channel: dict[str, Any], *, record_snapshot: bool = True) -> None:
        channel_id = channel.get("channelId")
        if not channel_id:
            return
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT first_found_at FROM channels WHERE channel_id = ?", (channel_id,)
            ).fetchone()
            first_found = existing["first_found_at"] if existing else now

            conn.execute(
                """
                INSERT INTO channels (
                    channel_id, handle, title, description, avatar_url,
                    subscribers, total_views, video_count, joined_date, country,
                    average_views, median_views, p25_views, p75_views,
                    most_viewed_video_views, views_to_subscribers_ratio,
                    variation_coefficient, positive_outliers_count,
                    uploads_per_month, average_duration_seconds,
                    topics_json, monetization_json, first_found_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(channel_id) DO UPDATE SET
                    handle = COALESCE(excluded.handle, channels.handle),
                    title = COALESCE(excluded.title, channels.title),
                    description = COALESCE(excluded.description, channels.description),
                    avatar_url = COALESCE(excluded.avatar_url, channels.avatar_url),
                    subscribers = COALESCE(excluded.subscribers, channels.subscribers),
                    total_views = COALESCE(excluded.total_views, channels.total_views),
                    video_count = COALESCE(excluded.video_count, channels.video_count),
                    joined_date = COALESCE(excluded.joined_date, channels.joined_date),
                    country = COALESCE(excluded.country, channels.country),
                    average_views = COALESCE(excluded.average_views, channels.average_views),
                    median_views = COALESCE(excluded.median_views, channels.median_views),
                    p25_views = COALESCE(excluded.p25_views, channels.p25_views),
                    p75_views = COALESCE(excluded.p75_views, channels.p75_views),
                    most_viewed_video_views = COALESCE(excluded.most_viewed_video_views, channels.most_viewed_video_views),
                    views_to_subscribers_ratio = COALESCE(excluded.views_to_subscribers_ratio, channels.views_to_subscribers_ratio),
                    variation_coefficient = COALESCE(excluded.variation_coefficient, channels.variation_coefficient),
                    positive_outliers_count = COALESCE(excluded.positive_outliers_count, channels.positive_outliers_count),
                    uploads_per_month = COALESCE(excluded.uploads_per_month, channels.uploads_per_month),
                    average_duration_seconds = COALESCE(excluded.average_duration_seconds, channels.average_duration_seconds),
                    topics_json = COALESCE(excluded.topics_json, channels.topics_json),
                    monetization_json = COALESCE(excluded.monetization_json, channels.monetization_json),
                    updated_at = excluded.updated_at
                """,
                (
                    channel_id,
                    channel.get("handle"),
                    channel.get("title"),
                    channel.get("description"),
                    channel.get("avatarUrl"),
                    channel.get("subscribers"),
                    channel.get("totalViews"),
                    channel.get("videoCount"),
                    channel.get("joinedDate"),
                    channel.get("country"),
                    channel.get("averageViews"),
                    channel.get("medianViews"),
                    channel.get("p25Views"),
                    channel.get("p75Views"),
                    channel.get("mostViewedVideoViews"),
                    channel.get("viewsToSubscribersRatio"),
                    channel.get("variationCoefficient"),
                    channel.get("positiveOutliersCount"),
                    channel.get("uploadsPerMonth"),
                    channel.get("averageDurationSeconds"),
                    json.dumps(channel.get("topics")) if channel.get("topics") is not None else None,
                    json.dumps(channel.get("monetization")) if channel.get("monetization") is not None else None,
                    first_found,
                    now,
                ),
            )

            if record_snapshot:
                # Record at most one snapshot per channel per UTC day
                today_prefix = now[:10]
                has_today = conn.execute(
                    "SELECT 1 FROM channel_snapshots WHERE channel_id = ? AND captured_at LIKE ? LIMIT 1",
                    (channel_id, f"{today_prefix}%"),
                ).fetchone()
                if not has_today:
                    conn.execute(
                        """
                        INSERT INTO channel_snapshots (
                            channel_id, captured_at, subscribers, total_views,
                            average_views, median_views, video_count
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            channel_id,
                            now,
                            channel.get("subscribers"),
                            channel.get("totalViews"),
                            channel.get("averageViews"),
                            channel.get("medianViews"),
                            channel.get("videoCount"),
                        ),
                    )

    def upsert_videos(self, videos: list[dict[str, Any]]) -> None:
        if not videos:
            return
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            for v in videos:
                vid = v.get("id")
                if not vid:
                    continue
                conn.execute(
                    """
                    INSERT INTO videos (
                        video_id, channel_id, channel_title, channel_handle,
                        title, description, tags_json, published_at,
                        duration_seconds, view_count, like_count, comment_count,
                        is_short, default_audio_language, average_views_ratio,
                        median_views_ratio, z_score, is_outlier,
                        sponsorblock_json, monetization_json, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(video_id) DO UPDATE SET
                        channel_id = COALESCE(excluded.channel_id, videos.channel_id),
                        channel_title = COALESCE(excluded.channel_title, videos.channel_title),
                        channel_handle = COALESCE(excluded.channel_handle, videos.channel_handle),
                        title = COALESCE(excluded.title, videos.title),
                        description = COALESCE(excluded.description, videos.description),
                        tags_json = COALESCE(excluded.tags_json, videos.tags_json),
                        published_at = COALESCE(excluded.published_at, videos.published_at),
                        duration_seconds = COALESCE(excluded.duration_seconds, videos.duration_seconds),
                        view_count = COALESCE(excluded.view_count, videos.view_count),
                        like_count = COALESCE(excluded.like_count, videos.like_count),
                        comment_count = COALESCE(excluded.comment_count, videos.comment_count),
                        is_short = COALESCE(excluded.is_short, videos.is_short),
                        default_audio_language = COALESCE(excluded.default_audio_language, videos.default_audio_language),
                        average_views_ratio = COALESCE(excluded.average_views_ratio, videos.average_views_ratio),
                        median_views_ratio = COALESCE(excluded.median_views_ratio, videos.median_views_ratio),
                        z_score = COALESCE(excluded.z_score, videos.z_score),
                        is_outlier = COALESCE(excluded.is_outlier, videos.is_outlier),
                        sponsorblock_json = COALESCE(excluded.sponsorblock_json, videos.sponsorblock_json),
                        monetization_json = COALESCE(excluded.monetization_json, videos.monetization_json),
                        updated_at = excluded.updated_at
                    """,
                    (
                        vid,
                        v.get("channelId"),
                        v.get("channelTitle"),
                        v.get("channelHandle"),
                        v.get("title"),
                        v.get("description"),
                        json.dumps(v.get("tags")) if v.get("tags") is not None else None,
                        v.get("publishedAt"),
                        v.get("durationSeconds"),
                        v.get("viewCount"),
                        v.get("likeCount"),
                        v.get("commentCount"),
                        1 if v.get("isShort") else 0,
                        v.get("defaultAudioLanguage"),
                        v.get("averageViewsRatio"),
                        v.get("medianViewsRatio"),
                        v.get("zScore"),
                        1 if v.get("isOutlier") else 0,
                        json.dumps(v.get("sponsorBlockSegments"))
                        if v.get("sponsorBlockSegments") is not None
                        else None,
                        json.dumps(v.get("monetization")) if v.get("monetization") is not None else None,
                        now,
                    ),
                )

    def get_channel(self, channel_id: str, max_age_hours: float | None = None) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM channels WHERE channel_id = ?", (channel_id,)
            ).fetchone()
        if not row:
            return None
        if max_age_hours is not None:
            updated = datetime.fromisoformat(row["updated_at"])
            age_h = (datetime.now(timezone.utc) - updated).total_seconds() / 3600.0
            if age_h > max_age_hours:
                return None
        return self._row_to_channel(row)

    def get_channel_videos(self, channel_id: str, limit: int = 60) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM videos WHERE channel_id = ? ORDER BY published_at DESC LIMIT ?",
                (channel_id, limit),
            ).fetchall()
        return [self._row_to_video(r) for r in rows]

    def get_channel_snapshots(self, channel_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM channel_snapshots WHERE channel_id = ? ORDER BY captured_at ASC",
                (channel_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def search_cached_channels(self, terms: list[str], limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if not terms:
                rows = conn.execute(
                    "SELECT * FROM channels ORDER BY updated_at DESC LIMIT ?", (limit,)
                ).fetchall()
            else:
                clauses = []
                params: list[Any] = []
                for term in terms:
                    like = f"%{term.lower()}%"
                    clauses.append(
                        "(LOWER(COALESCE(title,'')) LIKE ? OR LOWER(COALESCE(description,'')) LIKE ? OR LOWER(COALESCE(topics_json,'')) LIKE ?)"
                    )
                    params.extend([like, like, like])
                sql = f"SELECT * FROM channels WHERE {' OR '.join(clauses)} ORDER BY updated_at DESC LIMIT ?"
                params.append(limit)
                rows = conn.execute(sql, params).fetchall()
        return [self._row_to_channel(r) for r in rows]

    def search_cached_videos(self, terms: list[str], limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if not terms:
                rows = conn.execute(
                    "SELECT * FROM videos ORDER BY average_views_ratio DESC, view_count DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            else:
                clauses = []
                params: list[Any] = []
                for term in terms:
                    like = f"%{term.lower()}%"
                    clauses.append(
                        "(LOWER(COALESCE(title,'')) LIKE ? OR LOWER(COALESCE(tags_json,'')) LIKE ?)"
                    )
                    params.extend([like, like])
                sql = f"SELECT * FROM videos WHERE {' OR '.join(clauses)} ORDER BY average_views_ratio DESC, view_count DESC LIMIT ?"
                params.append(limit)
                rows = conn.execute(sql, params).fetchall()
        return [self._row_to_video(r) for r in rows]

    def compute_cohort_snapshot_momentum(self, channel_ids: list[str]) -> dict[str, Any]:
        """Compute cohort median/aggregate growth when >= 2 historical snapshots exist per channel."""
        changes: list[float] = []
        for cid in channel_ids:
            snaps = self.get_channel_snapshots(cid)
            if len(snaps) < 2:
                continue
            first = snaps[0]
            last = snaps[-1]
            v0 = first.get("median_views") or first.get("average_views")
            v1 = last.get("median_views") or last.get("average_views")
            if v0 and v1 and v0 > 0:
                changes.append(((v1 - v0) / v0) * 100.0)
        if not changes:
            return {
                "available": False,
                "channelsWithHistory": 0,
                "medianChangePct": None,
                "shareGrowingPct": None,
                "note": "No multi-day local snapshots yet. Run analyze_niche or niche-watchlist periodically to build local growth history.",
            }
        changes.sort()
        mid = len(changes) // 2
        median_chg = (
            changes[mid]
            if len(changes) % 2 == 1
            else (changes[mid - 1] + changes[mid]) / 2.0
        )
        growing = sum(1 for c in changes if c > 0)
        return {
            "available": True,
            "channelsWithHistory": len(changes),
            "medianChangePct": round(median_chg, 1),
            "shareGrowingPct": round((growing / len(changes)) * 100.0, 1),
        }

    def stats(self) -> dict[str, Any]:
        with self._connect() as conn:
            ch = conn.execute("SELECT COUNT(*) FROM channels").fetchone()[0]
            vid = conn.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
            snaps = conn.execute("SELECT COUNT(*) FROM channel_snapshots").fetchone()[0]
        return {
            "dbPath": str(self.db_path),
            "channelsIndexed": ch,
            "videosIndexed": vid,
            "snapshotsRecorded": snaps,
        }

    @staticmethod
    def _row_to_channel(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "channelId": row["channel_id"],
            "handle": row["handle"],
            "title": row["title"],
            "description": row["description"],
            "avatarUrl": row["avatar_url"],
            "subscribers": row["subscribers"],
            "totalViews": row["total_views"],
            "videoCount": row["video_count"],
            "joinedDate": row["joined_date"],
            "country": row["country"],
            "averageViews": row["average_views"],
            "medianViews": row["median_views"],
            "p25Views": row["p25_views"],
            "p75Views": row["p75_views"],
            "mostViewedVideoViews": row["most_viewed_video_views"],
            "viewsToSubscribersRatio": row["views_to_subscribers_ratio"],
            "variationCoefficient": row["variation_coefficient"],
            "positiveOutliersCount": row["positive_outliers_count"],
            "uploadsPerMonth": row["uploads_per_month"],
            "averageDurationSeconds": row["average_duration_seconds"],
            "topics": json.loads(row["topics_json"]) if row["topics_json"] else [],
            "monetization": json.loads(row["monetization_json"]) if row["monetization_json"] else None,
            "firstFoundAt": row["first_found_at"],
            "updatedAt": row["updated_at"],
        }

    @staticmethod
    def _row_to_video(row: sqlite3.Row) -> dict[str, Any]:
        vid = row["video_id"]
        return {
            "id": vid,
            "channelId": row["channel_id"],
            "channelTitle": row["channel_title"],
            "channelHandle": row["channel_handle"],
            "title": row["title"],
            "description": row["description"],
            "tags": json.loads(row["tags_json"]) if row["tags_json"] else [],
            "publishedAt": row["published_at"],
            "durationSeconds": row["duration_seconds"],
            "viewCount": row["view_count"],
            "likeCount": row["like_count"],
            "commentCount": row["comment_count"],
            "isShort": bool(row["is_short"]),
            "defaultAudioLanguage": row["default_audio_language"],
            "averageViewsRatio": row["average_views_ratio"],
            "medianViewsRatio": row["median_views_ratio"],
            "zScore": row["z_score"],
            "isOutlier": bool(row["is_outlier"]),
            "sponsorBlockSegments": (
                json.loads(row["sponsorblock_json"]) if row["sponsorblock_json"] else []
            ),
            "monetization": json.loads(row["monetization_json"]) if row["monetization_json"] else None,
            "url": f"https://www.youtube.com/watch?v={vid}",
            "thumbnails": {
                "medium": f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg",
                "high": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
            },
            "updatedAt": row["updated_at"],
        }
