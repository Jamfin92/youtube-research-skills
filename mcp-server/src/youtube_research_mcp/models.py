"""Identifier normalization, recency token parsing, and shared utilities."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{20,26}$")
HANDLE_RE = re.compile(r"^@[A-Za-z0-9._-]{2,60}$")

RECENCY_DAYS: dict[str, int] = {
    "week": 7,
    "month": 30,
    "trimester": 90,
    "semester": 180,
    "year": 365,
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
    host = (parsed.netloc or "").lower()
    path = parsed.path or ""

    if host in {"youtu.be", "www.youtu.be"}:
        candidate = path.strip("/").split("/")[0]
        if VIDEO_ID_RE.match(candidate):
            return candidate

    if "youtube.com" in host or "youtube-nocookie.com" in host:
        qs = parse_qs(parsed.query)
        if "v" in qs and qs["v"] and VIDEO_ID_RE.match(qs["v"][0]):
            return qs["v"][0]
        parts = [p for p in path.split("/") if p]
        if len(parts) >= 2 and parts[0] in {"shorts", "embed", "live", "v"}:
            if VIDEO_ID_RE.match(parts[1]):
                return parts[1]

    raise ValueError(f"Could not extract a valid 11-character YouTube video ID from: {raw!r}")


def normalize_channel_ref(raw: str) -> tuple[str, str]:
    """Normalize a channel ID, @handle, or URL into (kind, value).

    Returns one of:
      ("id", "UC...")
      ("handle", "@name")
      ("url", "https://www.youtube.com/...")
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
        parts = [p for p in (parsed.path or "").split("/") if p]
        if parts:
            if parts[0].startswith("@"):
                return ("handle", parts[0])
            if len(parts) >= 2 and parts[0] == "channel" and CHANNEL_ID_RE.match(parts[1]):
                return ("id", parts[1])
        return ("url", value)

    # Bare name without @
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


def recency_cutoff(token: str | None, now: datetime | None = None) -> datetime | None:
    """Convert a recency token (week|month|trimester|semester|year) or ISO date to UTC cutoff."""
    if not token:
        return None
    normalized = token.strip().lower()
    ref = now or datetime.now(timezone.utc)
    if normalized in RECENCY_DAYS:
        return ref - timedelta(days=RECENCY_DAYS[normalized])
    # Also accept YYYY-MM-DD or full ISO8601 defensively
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
