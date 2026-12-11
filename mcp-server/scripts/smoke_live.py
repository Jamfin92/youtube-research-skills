"""Live smoke test calling all 14 MCP tools over real stdio against public YouTube."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

TEST_CHANNEL = "@3blue1brown"
TEST_VIDEO = "aircAruvnKk"
TEST_QUERY = "3blue1brown neural networks"


async def call_json(session: ClientSession, name: str, args: dict) -> tuple[float, dict]:
    t0 = time.perf_counter()
    res = await session.call_tool(name, args)
    dt = time.perf_counter() - t0
    text = res.content[0].text if res.content else "{}"
    if res.is_error:
        return dt, {"_mcpError": True, "raw": text}
    try:
        return dt, json.loads(text)
    except json.JSONDecodeError:
        return dt, {"_parseError": True, "raw": text[:400]}


async def run_smoke() -> int:
    with tempfile.TemporaryDirectory(prefix="yt-mcp-smoke-") as tmp:
        env = dict(os.environ)
        env["YT_RESEARCH_DB_PATH"] = str(Path(tmp) / "smoke.db")
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "youtube_research_mcp.server"],
            env=env,
        )

        failures: list[str] = []
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                print(f"[tools/list] {len(tools.tools)} tools registered")

                checks: list[tuple[str, dict]] = [
                    ("get_server_status", {}),
                    ("get_channel", {"channel_id_or_handle": TEST_CHANNEL, "max_videos": 15, "inspect_descriptions": 2}),
                    ("get_channel_videos", {"channel_id_or_handle": TEST_CHANNEL, "max_videos": 15}),
                    ("get_channel_shorts", {"channel_id_or_handle": TEST_CHANNEL, "max_videos": 10}),
                    ("get_video", {"video_id": TEST_VIDEO}),
                    ("get_video_transcript", {"video_id": TEST_VIDEO, "max_seconds": 45}),
                    ("get_video_comments", {"video_id": TEST_VIDEO, "max_comments": 15}),
                    ("search_channels", {"query": [TEST_CHANNEL]}),
                    ("search_channels", {"query": ["linear algebra visualization"], "size": 5}),
                    ("search_outliers", {"query": ["python async tutorial"], "published_at_from": "year", "average_views_ratio_from": 1.2, "size": 5}),
                    ("search_related_channels", {"related_channel_id": TEST_CHANNEL, "size": 5}),
                    ("search_related_channels", {"related_channel_id": TEST_CHANNEL, "terminated": True}),
                    ("search_related_outliers", {"video_id": TEST_VIDEO, "published_at_from": "year", "average_views_ratio_from": 1.2, "size": 5}),
                    ("search_sponsors", {"query": ["tech review laptop"], "detection_type": "sponsored", "sample_channels": 4}),
                    ("analyze_niche", {"query": ["math animation visualization"], "sample_size": 5, "subscribers_from": 500}),
                    ("search_trending_formats", {"query": ["python programming"], "published_at_from": "year", "min_matches": 1, "size": 5}),
                ]

                for tool_name, args in checks:
                    dt, data = await call_json(session, tool_name, args)
                    if data.get("_mcpError") or data.get("_parseError"):
                        failures.append(f"{tool_name}({args}): ERROR -> {data.get('raw', '')[:200]}")
                        print(f"[FAIL] {tool_name} ({dt:.2f}s): {data.get('raw', '')[:160]}")
                        continue

                    summary = _summarize(tool_name, args, data)
                    ok, note = _validate(tool_name, args, data)
                    status = "PASS" if ok else "WARN"
                    if not ok:
                        failures.append(f"{tool_name}({args}): {note} | {summary}")
                    print(f"[{status}] {tool_name} ({dt:.2f}s): {summary}" + (f" -- {note}" if note else ""))

        if failures:
            print("\n=== ISSUES DETECTED ===")
            for f in failures:
                print(" -", f)
            return 1
        print("\nALL LIVE CHECKS PASSED.")
        return 0


def _summarize(tool: str, args: dict, d: dict) -> str:
    if tool == "get_server_status":
        return f"mode={d.get('backend', {}).get('mode')}, db={d.get('localIndex', {}).get('channelsIndexed')} ch"
    if tool in ("get_channel", "get_channel_videos"):
        ch = d.get("channel") or {}
        vids = d.get("videos") or []
        dates = sum(1 for v in vids if v.get("publishedAt"))
        views = sum(1 for v in vids if v.get("viewCount") is not None)
        return (
            f"cid={ch.get('channelId')} subs={ch.get('subscribers')} totalViews={ch.get('totalViews')} "
            f"videoCount={ch.get('videoCount')} joined={ch.get('joinedDate')} avg={ch.get('averageViews')} "
            f"med={ch.get('medianViews')} vids={len(vids)} (views={views}, dates={dates}) "
            f"outliers={ch.get('positiveOutliersCount')}"
        )
    if tool == "get_channel_shorts":
        return f"shorts={len(d.get('shorts') or [])}, avg={((d.get('channel') or {}).get('shortsStats') or {}).get('averageViews')}"
    if tool == "get_video":
        return (
            f"title={str(d.get('title'))[:40]!r} views={d.get('viewCount')} date={d.get('publishedAt')} "
            f"sb={len(d.get('sponsorBlockSegments') or [])} lang={d.get('defaultAudioLanguage')}"
        )
    if tool == "get_video_transcript":
        return f"avail={d.get('available')} lang={d.get('language')} events={d.get('eventCount')} chars={len(d.get('fullText') or '')}"
    if tool == "get_video_comments":
        return f"disabled={d.get('commentsDisabled')} count={d.get('count')}"
    if tool in ("search_channels", "search_outliers", "search_related_channels", "search_related_outliers"):
        if d.get("unavailable"):
            return f"unavailable=True ({str(d.get('reason'))[:60]})"
        hits = d.get("hits") or []
        return f"matched={d.get('totalMatched')} returned={len(hits)}"
    if tool == "search_sponsors":
        return f"sampled={d.get('channelsSampled')} brands={d.get('brandsFound')}"
    if tool == "analyze_niche":
        s = d.get("sample") or {}
        v = d.get("viewsPerVideo") or {}
        ns = d.get("newcomerSplit") or {}
        est = (ns.get("established") or {}).get("channelCount", 0)
        new = (ns.get("newcomersLastYear") or {}).get("channelCount", 0)
        return (
            f"channels={s.get('channelCount')} med={v.get('median')} "
            f"est={est} new={new} scores={d.get('formulaScores', {}).get('marketSize')}"
        )
    if tool == "search_trending_formats":
        return f"analyzed={d.get('outliersAnalyzed')} formulas={d.get('formulasFound')}"
    return str(list(d.keys()))


def _validate(tool: str, args: dict, d: dict) -> tuple[bool, str]:
    if tool in ("get_channel", "get_channel_videos"):
        ch = d.get("channel") or {}
        vids = d.get("videos") or []
        if not ch.get("channelId") or not vids:
            return False, "missing channelId or videos"
        if ch.get("subscribers") is None:
            return False, "subscribers is None"
        if ch.get("totalViews") is None:
            return False, "totalViews is None"
        if not ch.get("joinedDate"):
            return False, "joinedDate is missing"
        if args.get("channel_id_or_handle") == TEST_CHANNEL and (ch.get("videoCount") or 0) < 100:
            return False, f"videoCount expected >= 100 for {TEST_CHANNEL}, got {ch.get('videoCount')}"
        if ch.get("averageViews") is None:
            return False, "averageViews is None"
        if sum(1 for v in vids if v.get("publishedAt")) == 0:
            return False, "zero videos have publishedAt"
        return True, ""
    if tool == "get_channel_shorts":
        if not (d.get("shorts") or []):
            return False, "no shorts returned"
        shorts_stats = (d.get("channel") or {}).get("shortsStats") or {}
        if shorts_stats.get("averageViews") is None:
            return False, "shortsStats.averageViews is None"
        return True, ""
    if tool == "get_video":
        if not d.get("title") or d.get("viewCount") is None or not d.get("publishedAt"):
            return False, "missing title, viewCount, or publishedAt"
        return True, ""
    if tool == "get_video_transcript":
        if not d.get("available") or not d.get("events"):
            return False, "transcript unavailable"
        return True, ""
    if tool == "get_video_comments":
        if d.get("count", 0) == 0:
            return False, "zero comments returned"
        return True, ""
    if tool == "search_related_channels" and args.get("terminated"):
        return (bool(d.get("unavailable")), "" if d.get("unavailable") else "expected unavailable=True")
    if tool in ("search_channels", "search_outliers", "search_related_channels", "search_related_outliers"):
        if len(d.get("hits") or []) == 0:
            return False, "zero hits returned"
        return True, ""
    if tool == "search_sponsors":
        if d.get("channelsSampled", 0) == 0:
            return False, "zero channels sampled"
        return True, ""
    if tool == "analyze_niche":
        if (d.get("sample") or {}).get("channelCount", 0) == 0:
            return False, "zero channels in niche cohort"
        ns = d.get("newcomerSplit") or {}
        est_count = (ns.get("established") or {}).get("channelCount", 0)
        new_count = (ns.get("newcomersLastYear") or {}).get("channelCount", 0)
        if est_count + new_count == 0:
            return False, "newcomerSplit has zero established and zero newcomersLastYear"
        return True, ""
    if tool == "search_trending_formats":
        if d.get("formulasFound", 0) == 0:
            return False, "zero formulas extracted"
        return True, ""
    return True, ""


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run_smoke()))
