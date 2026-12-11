# YouTube Research Skills (Self-Hosted MCP)

Agent skills, six research agency roles, three playbooks, and a **self-hosted, local-first YouTube Research MCP server** (`mcp-server/`).

Forked and adapted from [`TubeLabHQ/youtube-research-skills`](https://github.com/TubeLabHQ/youtube-research-skills) at pinned commit `d47dead0ebda05f00914b762b38c7c9352b460ee` (see [`SOURCE.md`](SOURCE.md) and [`UPSTREAM-REVIEW.md`](UPSTREAM-REVIEW.md)). All remote TubeLab dependencies, credit gates, branding, and remote doc fetches have been replaced with our own local MCP server.

## Quick start

### 1. Install the local MCP server

Requires Python 3.11+ and [`uv`](https://docs.astral.sh/uv/).

```bash
uv sync --directory mcp-server --extra dev
uv run --directory mcp-server pytest
```

### 2. Optional: configure `YOUTUBE_API_KEY`

The server works out of the box with **zero API keys** using `yt-dlp`, `youtube-transcript-api`, the SponsorBlock public API, YouTube Atom RSS, and a local SQLite cache (`~/.local/share/youtube-research-mcp/index.db`).

Setting `YOUTUBE_API_KEY` optionally enables YouTube Data API v3 for faster search, exact channel `joinedDate`, total lifetime views, and comment pagination.

### 3. Connect the MCP server

`.mcp.json` registers the stdio server automatically when working inside this repo:

```json
{
  "mcpServers": {
    "youtube-research": {
      "type": "stdio",
      "command": "uv",
      "args": ["run", "--directory", "mcp-server", "youtube-research-mcp"]
    }
  }
}
```

If registering globally in another workspace, replace `"mcp-server"` with the absolute path `/path/to/youtube-research-skills/mcp-server`.

## What's included

- **`mcp-server/`** — Local-first Python MCP server exposing 14 tools (`get_server_status`, `get_channel`, `get_channel_videos`, `get_channel_shorts`, `get_video`, `get_video_transcript`, `get_video_comments`, `search_outliers`, `search_channels`, `search_related_channels`, `search_related_outliers`, `search_sponsors`, `analyze_niche`, `search_trending_formats`) backed by live YouTube extraction and a local SQLite snapshot/index cache.
- **`skills/`** — 17 research workflow skills + 1 data-layer skill (`youtube-research-mcp`):
  - Discovery: `niche-finder`, `niche-bending`, `niche-validator`, `niche-watchlist`
  - Strategy & Channel Analysis: `reverse-engineer-niche`, `reverse-engineer-channel`, `roast-channel`, `audit-channel-risk`
  - Content & Packaging: `trend-report`, `video-ideation`, `title-formulas`, `thumbnail-concepts`, `script-breakdown`, `comment-mining`
  - Monetization: `revenue-maxxing`, `sponsor-prospecting`, `creator-prospecting`
- **`agents/`** — Six role wrappers (`niche-scout`, `validator`, `trend-analyst`, `script-analyst`, `packaging-team`, `monetization-team`).
- **`playbooks/`** — Multi-skill chains (`youtube-agency`, `launch-a-faceless-channel`, `monthly-client-report`).

## Honest data boundaries

Public YouTube does not expose private YouTube Studio analytics. Our MCP computes outlier ratios, z-scores, topic similarity, title formulas, description/SponsorBlock brand detections, and local SQLite snapshot history live, and returns explicit `null` for private fields rather than guessing:

- Audience demographics (age, gender, income tier, region)
- AdSense on/off status and lost-ads dates
- RPM bands and monthly ad revenue estimates
- Terminated-channel archives
- Pre-computed AI-made / faceless / Content Authenticity ML flags

## Validation & tests

```bash
node scripts/validate-skills.mjs
uv run --directory mcp-server pytest -v
```

## License

MIT — see [`LICENSE`](LICENSE) and [`SOURCE.md`](SOURCE.md).
