# Upstream Source & Provenance

| Field | Value |
| --- | --- |
| Upstream repo | https://github.com/TubeLabHQ/youtube-research-skills |
| Pinned commit | `d47dead0ebda05f00914b762b38c7c9352b460ee` (upstream `main` head, 2026-12-09) |
| Upstream plugin version | `0.19.0` |
| Local pin tag | `upstream-d47dead-2026-12-11` |
| Local pin branch | `upstream-pinned` |
| Pinned / reviewed date | 2026-12-11 |
| License | MIT (Copyright (c) 2026 TubeLab; preserved in `LICENSE`) |
| Review record | [`UPSTREAM-REVIEW.md`](UPSTREAM-REVIEW.md) — Verdict: **PASS WITH EXCLUSIONS** |

## Modifications on `main`

- Replaced the remote TubeLab MCP (`https://public-api.tubelab.net/mcp`) with a self-hosted, local-first Python MCP server in `mcp-server/` (`youtube-research-mcp`), backed by `yt-dlp`, `youtube-transcript-api`, SponsorBlock API, optional YouTube Data API v3 (`YOUTUBE_API_KEY`), and a local SQLite index/snapshot cache.
- Replaced `skills/tubelab-mcp/` with `skills/youtube-research-mcp/` (zero remote doc fetching).
- Updated all 17 workflow skills, 6 agents, 3 playbooks, `.mcp.json`, `.claude-plugin/*`, `AGENTS.md`, `README.md`, and `scripts/validate-skills.mjs` to use `youtube-research-mcp` and honestly document public-YouTube vs. proprietary-index boundaries.
- Applied all security review exclusions (removed TubeLab branding/Google Fonts from HTML templates, added HTML-escaping and no-auto-open requirements, gated arbitrary third-party offer URL fetches in `revenue-maxxing`).
