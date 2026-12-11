"""Statistical helpers: outlier scoring, channel metrics, niche scores, and title formulas."""

from __future__ import annotations

import math
import re
import statistics
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from .models import parse_iso_datetime

STOPWORDS: frozenset[str] = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "but", "by", "for", "from",
        "has", "have", "how", "i", "in", "into", "is", "it", "its", "me", "my",
        "no", "not", "of", "on", "or", "our", "out", "so", "that", "the", "their",
        "them", "they", "this", "to", "up", "us", "was", "we", "what", "when",
        "where", "which", "who", "why", "will", "with", "you", "your", "video",
        "youtube", "channel", "new", "best", "make", "get", "one", "all", "can",
        "just", "more", "about", "like", "dont", "don't", "do", "does", "did",
    }
)


def percentile(sorted_values: list[float], pct: float) -> float | None:
    """Compute linear-interpolated percentile (0..100) from a pre-sorted list."""
    if not sorted_values:
        return None
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    k = (len(sorted_values) - 1) * (pct / 100.0)
    low = math.floor(k)
    high = math.ceil(k)
    if low == high:
        return float(sorted_values[int(k)])
    return float(sorted_values[low] + (sorted_values[high] - sorted_values[low]) * (k - low))


def compute_channel_metrics(
    videos: list[dict[str, Any]],
    subscribers: int | None = None,
    *,
    now: datetime | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Compute channel-level aggregates and per-video outlier metrics.

    Returns (channel_stats, enriched_videos).
    """
    view_values = [int(v["viewCount"]) for v in videos if v.get("viewCount") is not None]
    if not view_values:
        empty_stats = {
            "sampleVideoCount": len(videos),
            "averageViews": None,
            "medianViews": None,
            "p25Views": None,
            "p75Views": None,
            "mostViewedVideoViews": None,
            "viewsToSubscribersRatio": None,
            "medianViewsToSubscribersRatio": None,
            "variationCoefficient": None,
            "positiveOutliersCount": 0,
            "uploadsPerMonth": None,
            "averageDurationSeconds": None,
        }
        return empty_stats, [dict(v) for v in videos]

    sorted_views = sorted(view_values)
    avg_views = statistics.fmean(view_values)
    med_views = statistics.median(view_values)
    p25 = percentile(sorted_views, 25)
    p75 = percentile(sorted_views, 75)
    stdev = statistics.pstdev(view_values) if len(view_values) > 1 else 0.0
    cv = round(stdev / avg_views, 3) if avg_views > 0 else None

    vts = round(avg_views / subscribers, 3) if subscribers and subscribers > 0 else None
    mvts = round(med_views / subscribers, 3) if subscribers and subscribers > 0 else None

    enriched: list[dict[str, Any]] = []
    outliers_count = 0
    for v in videos:
        item = dict(v)
        vc = item.get("viewCount")
        if vc is not None and avg_views > 0:
            avg_ratio = round(vc / avg_views, 2)
            med_ratio = round(vc / med_views, 2) if med_views > 0 else None
            z_score = round((vc - avg_views) / stdev, 2) if stdev > 0 else 0.0
            is_outlier = avg_ratio >= 2.0 or (z_score >= 1.5 and avg_ratio >= 1.5)
            if is_outlier:
                outliers_count += 1
            item["averageViewsRatio"] = avg_ratio
            item["medianViewsRatio"] = med_ratio
            item["zScore"] = z_score
            item["isOutlier"] = is_outlier
        else:
            item.setdefault("averageViewsRatio", None)
            item.setdefault("medianViewsRatio", None)
            item.setdefault("zScore", None)
            item.setdefault("isOutlier", False)
        enriched.append(item)

    # Upload cadence (videos per 30 days across date span of sampled videos)
    dates = [
        dt
        for v in videos
        if (dt := parse_iso_datetime(v.get("publishedAt"))) is not None
    ]
    uploads_per_month: float | None = None
    if len(dates) >= 2:
        newest = max(dates)
        oldest = min(dates)
        span_days = max((newest - oldest).total_seconds() / 86400.0, 1.0)
        uploads_per_month = round((len(dates) / span_days) * 30.0, 2)
    elif len(dates) == 1 and now is not None:
        span_days = max((now - dates[0]).total_seconds() / 86400.0, 30.0)
        uploads_per_month = round((1.0 / span_days) * 30.0, 2)

    durations = [
        int(v["durationSeconds"])
        for v in videos
        if v.get("durationSeconds") is not None and int(v["durationSeconds"]) > 0
    ]
    avg_duration = round(statistics.fmean(durations)) if durations else None

    stats = {
        "sampleVideoCount": len(videos),
        "averageViews": round(avg_views),
        "medianViews": round(med_views),
        "p25Views": round(p25) if p25 is not None else None,
        "p75Views": round(p75) if p75 is not None else None,
        "mostViewedVideoViews": max(view_values),
        "viewsToSubscribersRatio": vts,
        "medianViewsToSubscribersRatio": mvts,
        "variationCoefficient": cv,
        "positiveOutliersCount": outliers_count,
        "uploadsPerMonth": uploads_per_month,
        "averageDurationSeconds": avg_duration,
    }
    return stats, enriched


def compile_title_pattern(pattern: str) -> re.Pattern[str]:
    """Compile a wildcard titlePattern (e.g., 'Why * Failed') into a case-insensitive regex."""
    cleaned = pattern.strip()
    if "*" not in cleaned or len(re.findall(r"[A-Za-z0-9]", cleaned)) < 2:
        raise ValueError("titlePattern must include '*' and at least two alphanumeric characters")
    parts = [re.escape(part) for part in cleaned.split("*")]
    regex_str = r".+".join(parts)
    return re.compile(regex_str, re.IGNORECASE)


def title_pattern_to_query(pattern: str) -> str:
    """Convert a wildcard pattern like 'Why * Failed' into a plain YouTube search query."""
    words = [p.strip() for p in pattern.split("*") if p.strip()]
    return " ".join(words)


def tokenize_topics(texts: list[str], top_k: int = 12) -> list[str]:
    """Extract top non-stopword topic tokens/bigrams from titles, tags, or descriptions."""
    unigrams: Counter[str] = Counter()
    bigrams: Counter[str] = Counter()
    for text in texts:
        if not text:
            continue
        tokens = [
            t
            for t in re.findall(r"[a-zA-Z0-9][a-zA-Z0-9'-]{1,}", text.lower())
            if t not in STOPWORDS and not t.isdigit() and len(t) >= 3
        ]
        unigrams.update(tokens)
        for a, b in zip(tokens, tokens[1:]):
            bigrams[f"{a} {b}"] += 1

    top_bi = [term for term, count in bigrams.most_common(top_k // 2) if count >= 2]
    top_uni = [term for term, _ in unigrams.most_common(top_k)]
    seen: set[str] = set()
    result: list[str] = []
    for term in top_bi + top_uni:
        if term not in seen:
            seen.add(term)
            result.append(term)
        if len(result) >= top_k:
            break
    return result


def jaccard_similarity(tokens_a: set[str], tokens_b: set[str]) -> float:
    """Compute Jaccard similarity between two token sets."""
    if not tokens_a or not tokens_b:
        return 0.0
    union = tokens_a | tokens_b
    return round(len(tokens_a & tokens_b) / len(union), 4) if union else 0.0


def compute_niche_formula_scores(
    channels: list[dict[str, Any]],
    *,
    assumed_low_rpm: float | None = None,
) -> dict[str, Any]:
    """Compute transparent 0..100 niche scores (excluding channels under 1,000 subs).

    Matches the transparent formula documented in niche-validator:
      - Market Size = min(100, avg(mostViewedVideo / 1_000_000) * 100)
      - Unsaturated = min(100, avg(avgViews / subscribers) / 1.1 * 100)
      - Profitable  = min(100, (lowRpm / 7.0) * 100) if assumed_low_rpm supplied else None
    """
    eligible = [
        c
        for c in channels
        if (c.get("subscribers") or 0) >= 1000
        and c.get("averageViews") is not None
        and c.get("mostViewedVideoViews") is not None
    ]
    if not eligible:
        return {
            "eligibleChannelCount": 0,
            "marketSize": None,
            "unsaturated": None,
            "profitable": None,
            "note": "No eligible channels with >= 1,000 subscribers and video view stats.",
        }

    # Outlier channel filter: drop channels whose views/sub > 3x median ratio
    ratios = [c["averageViews"] / c["subscribers"] for c in eligible]
    med_ratio = statistics.median(ratios)
    filtered = [c for c in eligible if (c["averageViews"] / c["subscribers"]) <= max(med_ratio * 3.0, 0.01)]
    excluded = [c.get("title") or c.get("channelId") for c in eligible if c not in filtered]
    if not filtered:
        filtered = eligible
        excluded = []

    avg_top_video = statistics.fmean(c["mostViewedVideoViews"] for c in filtered)
    avg_ratio = statistics.fmean(c["averageViews"] / c["subscribers"] for c in filtered)

    market_size = min(100, round((avg_top_video / 1_000_000.0) * 100))
    unsaturated = min(100, round((avg_ratio / 1.1) * 100))
    profitable = (
        min(100, round((assumed_low_rpm / 7.0) * 100))
        if assumed_low_rpm is not None and assumed_low_rpm > 0
        else None
    )

    def band(score: int | None) -> str | None:
        if score is None:
            return None
        if score < 50:
            return "weak"
        if score <= 70:
            return "fair"
        return "strong"

    return {
        "eligibleChannelCount": len(filtered),
        "excludedOutlierChannels": excluded,
        "marketSize": {"score": market_size, "band": band(market_size)},
        "unsaturated": {"score": unsaturated, "band": band(unsaturated)},
        "profitable": (
            {"score": profitable, "band": band(profitable), "assumedLowRpm": assumed_low_rpm}
            if profitable is not None
            else {
                "score": None,
                "band": None,
                "note": "RPM is private to YouTube Studio; pass assumed_low_rpm to compute a scenario score.",
            }
        ),
    }


# ---------------------------------------------------------------------------
# Structural title formula extraction & click trigger detection
# ---------------------------------------------------------------------------

TITLE_ARCHETYPES: list[tuple[re.Pattern[str], str, str, list[str]]] = [
    (
        re.compile(r"^i\s+(tried|tested|built|spent|lived|survived|used|ate|worked)\b.*\b(for|in)\s+\d+\s+(hours?|days?|weeks?|months?|years?)\b", re.I),
        "I [ACTION] [TOPIC] for [TIMEFRAME]",
        "I * for *",
        ["personal experiment", "timeframe anchor", "curiosity gap"],
    ),
    (
        re.compile(r"^why\b.*\b(fail|failed|failing|died|dying|stopped|quit|broke|collapsed|ruined|dead)\b", re.I),
        "Why [SUBJECT] Failed / Died",
        "Why * Failed",
        ["negativity bias", "post-mortem curiosity"],
    ),
    (
        re.compile(r"^why\b", re.I),
        "Why [SUBJECT] [OUTCOME]",
        "Why *",
        ["curiosity gap", "explanation promise"],
    ),
    (
        re.compile(r"^how\s+i\b", re.I),
        "How I [ACHIEVED / BUILT] [RESULT]",
        "How I *",
        ["first-person proof", "aspirational result"],
    ),
    (
        re.compile(r"^how\s+to\b", re.I),
        "How to [ACTION / OUTCOME]",
        "How to *",
        ["direct utility", "search intent"],
    ),
    (
        re.compile(r"^\$[\d,.]+[kmb]?\s+(vs\.?|versus)\s+\$[\d,.]+[kmb]?", re.I),
        "$[LOW] vs $[HIGH] [TOPIC]",
        "$* vs $*",
        ["price contrast", "visual comparison"],
    ),
    (
        re.compile(r"\b(vs\.?|versus)\b", re.I),
        "[OPTION A] vs [OPTION B]",
        "* vs *",
        ["comparison", "decision helper"],
    ),
    (
        re.compile(r"^\d+\s+(things|ways|mistakes|habits|rules|tips|lessons|reasons|signs|tools|secrets|steps)\b", re.I),
        "[NUMBER] [ITEMS] That [OUTCOME]",
        "* That *",
        ["listicle", "specificity"],
    ),
    (
        re.compile(r"^(stop|don't|do not|never)\b", re.I),
        "Stop / Never [COMMON MISTAKE]",
        "Stop *",
        ["warning", "loss aversion"],
    ),
    (
        re.compile(r"^the\s+(truth|real reason|secret|dark side|hidden|untold)\b", re.I),
        "The Truth / Real Reason About [TOPIC]",
        "The * About *",
        ["insider reveal", "curiosity gap"],
    ),
    (
        re.compile(r"\b(explained|in \d+\s+minutes?)\b", re.I),
        "[COMPLEX TOPIC] Explained (in [TIME])",
        "* Explained",
        ["compression", "clarity promise"],
    ),
    (
        re.compile(r"^i\s+(asked|interviewed|hired|bought|quit|left|moved)\b", re.I),
        "I [BOLD ACTION] [SUBJECT]",
        "I *",
        ["personal stakes", "story hook"],
    ),
]


def detect_click_triggers(title: str) -> list[str]:
    """Detect psychological click triggers present in a video title."""
    triggers: list[str] = []
    if re.search(r"\$[\d,.]+|\b\d+[%kKmMbB]\b|\b\d{2,}\b", title):
        triggers.append("specific number / money")
    if re.search(r"\b\d+\s+(seconds?|minutes?|hours?|days?|weeks?|months?|years?)\b", title, re.I):
        triggers.append("timeframe")
    if re.search(r"\b(never|stop|don't|mistake|worst|ruin|fail|died|dead|scam|trap|warning)\b", title, re.I):
        triggers.append("warning / loss aversion")
    if re.search(r"\b(secret|truth|nobody|no one|hidden|actually|real reason|exposed)\b", title, re.I):
        triggers.append("curiosity / reveal")
    if re.search(r"\b(vs\.?|versus|cheap|expensive|best|worst)\b", title, re.I):
        triggers.append("contrast / comparison")
    if re.search(r"^i\s+|my\s+", title, re.I):
        triggers.append("first-person story")
    if "(" in title or "[" in title or ":" in title:
        triggers.append("hook parenthetical / subtitle")
    return triggers or ["direct topic promise"]


def classify_title_formula(title: str) -> tuple[str, str, list[str]]:
    """Map a video title to a structural (framework, wildcard_pattern, click_triggers) tuple."""
    stripped = title.strip()
    for regex, framework, pattern, triggers in TITLE_ARCHETYPES:
        if regex.search(stripped):
            combined = list(dict.fromkeys(triggers + detect_click_triggers(stripped)))
            return framework, pattern, combined

    # Fallback: generalize numbers, currency, years, and parentheticals
    gen = re.sub(r"\$[\d,.]+[kKmMbB]?", "[$AMOUNT]", stripped)
    gen = re.sub(r"\b(19|20)\d{2}\b", "[YEAR]", gen)
    gen = re.sub(r"\b\d+\b", "[N]", gen)
    words = gen.split()
    if len(words) >= 4:
        lead = " ".join(words[:2])
        tail = words[-1]
        framework = f"{lead} [TOPIC] {tail}"
        pattern = f"{lead} * {tail}"
    else:
        framework = "[TOPIC] — Direct Statement"
        pattern = f"*{words[0]}*" if words else "*"
    return framework, pattern, detect_click_triggers(stripped)


def extract_title_formulas(
    videos: list[dict[str, Any]],
    *,
    min_matches: int = 2,
    size: int = 15,
) -> list[dict[str, Any]]:
    """Group outlier videos into reusable title formulas with counts, avg ratio, and examples."""
    groups: dict[str, dict[str, Any]] = {}
    for v in videos:
        title = (v.get("title") or "").strip()
        if not title:
            continue
        framework, pattern, triggers = classify_title_formula(title)
        bucket = groups.setdefault(
            framework,
            {
                "framework": framework,
                "pattern": pattern,
                "triggers": Counter(),
                "videos": [],
                "channels": set(),
            },
        )
        bucket["videos"].append(v)
        if v.get("channelId"):
            bucket["channels"].add(v["channelId"])
        bucket["triggers"].update(triggers)

    results: list[dict[str, Any]] = []
    for bucket in groups.values():
        vids = bucket["videos"]
        if len(vids) < min_matches:
            continue
        ratios = [v["averageViewsRatio"] for v in vids if v.get("averageViewsRatio") is not None]
        avg_ratio = round(statistics.fmean(ratios), 2) if ratios else None
        top_examples = sorted(
            vids,
            key=lambda x: (x.get("averageViewsRatio") or 0.0, x.get("viewCount") or 0),
            reverse=True,
        )[:5]
        results.append(
            {
                "framework": bucket["framework"],
                "pattern": bucket["pattern"],
                "overallStats": {
                    "docCount": len(vids),
                    "channelCount": len(bucket["channels"]),
                    "averageViewsRatio": avg_ratio,
                },
                "clickTriggers": [t for t, _ in bucket["triggers"].most_common(4)],
                "exampleVideos": [
                    {
                        "id": ex.get("id"),
                        "title": ex.get("title"),
                        "channelId": ex.get("channelId"),
                        "channelTitle": ex.get("channelTitle"),
                        "channelHandle": ex.get("channelHandle"),
                        "viewCount": ex.get("viewCount"),
                        "averageViewsRatio": ex.get("averageViewsRatio"),
                        "publishedAt": ex.get("publishedAt"),
                        "url": ex.get("url"),
                    }
                    for ex in top_examples
                ],
            }
        )

    results.sort(
        key=lambda r: (
            r["overallStats"]["channelCount"],
            r["overallStats"]["docCount"],
            r["overallStats"]["averageViewsRatio"] or 0.0,
        ),
        reverse=True,
    )
    return results[:size]
