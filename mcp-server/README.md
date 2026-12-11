# `youtube-research-mcp`

Self-hosted, local-first MCP server for YouTube research. Replaces the remote TubeLab MCP with zero subscription cost and zero required API keys.

## How it works

- **Zero-key default backend:** `yt-dlp` (channel tabs, video metadata, search, comments, subtitle fallback) + `youtube-transcript-api` (fast transcripts) + **SponsorBlock public API** (crowd-sourced sponsor/self-promo timestamps) + **YouTube Atom RSS** (exact publish timestamps for latest uploads).
- **Optional YouTube Data API v3:** Set `YOUTUBE_API_KEY` in the environment to accelerate search, exact channel creation dates (`joinedDate`), total lifetime views, and comment pagination.
- **Local SQLite research index (`YT_RESEARCH_DB_PATH`):** Defaults to `~/.local/share/youtube-research-mcp/index.db`. Persists channels, videos, computed outlier ratios/z-scores, monetization detections, and daily snapshots so local growth momentum accumulates over time.

## Setup

```bash
cd mcp-server
uv sync --extra dev
uv run pytest
```

## Running manually (stdio)

```bash
uv run --directory mcp-server youtube-research-mcp
```

## Honest capability boundaries

Public YouTube does **not** expose private YouTube Studio data. These fields are returned as `null` and never fabricated:

- Audience demographics (age, gender, income tier, country breakdown)
- AdSense monetization status and lost-ads dates
- RPM bands and monthly AdSense revenue estimates
- Terminated-channel archives
- Pre-computed AI-made / faceless / Content Authenticity ML flags (judge visually from thumbnails and transcripts)
