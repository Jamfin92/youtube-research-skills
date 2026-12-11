# Agent routing guide

This repository is a set of Agent Skills for YouTube research on top of our self-hosted `youtube-research-mcp` server (`mcp-server/`). Skills live in `skills/<name>/SKILL.md`. Read the one that matches the ask, then follow it. `skills/youtube-research-mcp` is the data layer every workflow skill names; load it when a tool call fails, returns nothing, or you are unsure which filter to use.

## Which skill for which ask

| The user asks | Load |
|---|---|
| Find a niche, unsaturated niches, faceless ideas, niches that earn beyond AdSense, twist or combine niches | `niche-finder` |
| Bend this channel's format into another market, niche bending, which proven formats can I bring to my market | `niche-bending` |
| What is working in X, why did this video blow up, trend report, weekly digest, hooks to steal this month | `trend-report` |
| Video ideas for my channel, what should I make next | `video-ideation` |
| Roast or analyze a channel, mine or anyone's, why did views drop, what to change first | `roast-channel` |
| Will my channel get demonetized or terminated, is my channel at risk, audit my channels for monetization risk | `audit-channel-risk` |
| Reverse engineer a channel, what works for it, its title, thumbnail and hook formulas, how it grew and earns, what can I copy from it | `reverse-engineer-channel` |
| Thumbnail for this video or title or script, thumbnail concepts, generate thumbnails, which thumbnails work in a niche | `thumbnail-concepts` |
| Is X worth entering, is this niche saturated, go or no-go, score this niche, compare a shortlist of niches | `niche-validator` |
| Titles for my video, title formulas, trending title templates, rewrite a title, a title and a thumbnail together (titles first) | `title-formulas` |
| Reverse engineer a niche, niche guidelines, what works and what flops in X, what to avoid, who are my competitors, how do I compare, competitive landscape, who is growing in my space | `reverse-engineer-niche` |
| What do viewers ask or complain about, voice of audience, comments | `comment-mining` |
| Script structure, beat sheet, hook of this video, script skeleton, how the top videos of a niche or channel are built | `script-breakdown` |
| Monetization gaps for my channel, what to sell, how channels like mine make money, raise RPM, build a newsletter or products | `revenue-maxxing` |
| Find sponsors for my channel, who could sponsor me, which brands should I pitch, who sponsors channels in this niche, affiliate programs for my channel (the creator's side) | `sponsor-prospecting` |
| Find creators to sponsor for our product, which channels should we sponsor, creator prospect list, match creators to a buyer (the brand's side) | `creator-prospecting` |
| Watch a niche, which channels broke out since last run, scheduled digest | `niche-watchlist` |
| How do `youtube-research-mcp` tools work, filters, local SQLite cache, optional `YOUTUBE_API_KEY` | `youtube-research-mcp` |

Ordered chains for common jobs live in `playbooks/` (run the whole agency, launch a faceless channel, monthly client report).

## Roles (Claude Code agents)

The plugin ships six agents in `agents/`, one per role. Each loads the skills below and returns the skill's report. On other clients, load the skills directly.

| Agent | Skills |
|---|---|
| 🔭 `niche-scout` | `niche-finder`; `niche-bending` to bend one channel's format, or a proven one, into new markets; `niche-watchlist` to watch a niche over time |
| ⚖️ `validator` | `niche-validator` |
| 📈 `trend-analyst` | `trend-report` |
| 🎬 `script-analyst` | `script-breakdown` |
| 🎨 `packaging-team` | `title-formulas`, then `thumbnail-concepts` for the chosen title |
| 💰 `monetization-team` | `revenue-maxxing`; `sponsor-prospecting` when a creator asks which brands to pitch; `creator-prospecting` when the user is a brand choosing channels to sponsor |

## Rules every skill follows

1. Always set `published_at_from` using recency tokens (`week`, `month`, `trimester`, `semester`, `year`), never hard-coded ISO dates. Widen one step at a time and say so. Leave `published_at_from` off handle lookups, `search_sponsors`, and `analyze_niche`.
2. Keep quality hygiene on: keep low-effort `exclude_keyword` / `exclude_niche` filters active, drop Shorts unless studying Shorts, and verify quality visually from thumbnails and titles.
3. Rank by `averageViewsRatio`, not raw views. Show both alongside subscriber counts.
4. Every finding carries its proof from a tool response: channel (handle) · video title verbatim · views · ratio · date. Invent nothing.
5. Link everything you cite: videos, channels, moments, brands and products. Use a URL from tool data, never a guessed one. A sponsor that was only heard links to the video moment where it was said.
6. Look at the thumbnail of every video you analyze. Fetch the image from its link and open it.
7. Never fabricate private YouTube Studio fields (audience demographics, AdSense status, lost-ads dates, RPM bands, or terminated channels). Write `"not available"` where public data cannot provide a figure.
8. All local MCP calls are free, but pace requests sensibly to avoid YouTube rate limiting. Reuse cached channel reads in the local SQLite index (`~/.local/share/youtube-research-mcp/index.db`).
9. Write reports in plain language. Use short, full sentences, not dense or telegraphic notes, and no jargon.
10. End with the artifact laid out in the skill's "Output Format" section. Always HTML-escape interpolated YouTube strings in HTML reports, and do not auto-open local HTML files or arbitrary third-party offer URLs without user confirmation.
11. If the `youtube-research` MCP is not connected, say so before you start. Quote the skill's "Without the MCP" line, name what is missing, and write `"not available"` where a number is missing.

## Connecting the local MCP

- **Claude Code / local clients:** `.mcp.json` registers `uv run --directory mcp-server youtube-research-mcp` over stdio.
- **First-time setup:** run `uv sync --directory mcp-server` once so dependencies are installed into `mcp-server/.venv`.
- **Optional acceleration:** export `YOUTUBE_API_KEY` to enable YouTube Data API v3 for faster search, exact `joinedDate`, and comment pagination. Without it, the server runs locally via `yt-dlp`, `youtube-transcript-api`, SponsorBlock, and YouTube RSS.

## Repo conventions for contributors

See `CONTRIBUTING.md`, `SOURCE.md`, and `UPSTREAM-REVIEW.md`. Each workflow skill is one self-contained `SKILL.md` with the sections Overview · Workflow · Output Format · Common Pitfalls. Run `node scripts/validate-skills.mjs` and `uv run --directory mcp-server pytest` before committing.
