# Security & Safety Review: `TubeLabHQ/youtube-research-skills`

| Field | Value |
| --- | --- |
| Reviewed tree | `TubeLabHQ/youtube-research-skills` at `d47dead0ebda05f00914b762b38c7c9352b460ee` (tag `upstream-d47dead-2026-12-11`, plugin version `0.19.0`) |
| Reviewed | 2026-12-11, by an independent read-only reviewer agent with fresh context. Zero repo scripts executed before review. |
| Verdict | **PASS WITH EXCLUSIONS** — Clean of prompt injection, malware, obfuscation, hidden Unicode, hooks, credential access, and destructive autonomous actions. Safe to adapt from the pinned commit with the exclusions below applied. |

## Contents Audited (64 files, 0 symlinks, 0 hooks, 0 compiled binaries)

- 18 skills (`skills/*/SKILL.md`: 1 data-layer skill `tubelab-mcp`, 17 workflow skills)
- 6 agent routing definitions (`agents/*.md`)
- 3 playbooks (`playbooks/*.md`)
- 1 read-only validator script (`scripts/validate-skills.mjs`, zero dependencies, no network/writes/subprocesses)
- Root configs & docs (`.mcp.json`, `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `.github/workflows/validate.yml`, `package.json`, `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, `LICENSE`, `README.md`)
- 24 example outputs under `examples/` (14 Markdown, 6 HTML, 2 JSON, 1 PNG verified clean of metadata chunks)

## Safety Checks Passed

- **Prompt injection / jailbreaks / hidden Unicode / hidden HTML:** Clean across all 63 UTF-8 text files. No zero-width, bidi, or tag Unicode; no HTML comments, `<iframe>`, `<form>`, inline `on*=` handlers, `javascript:` URIs, or JS network/storage calls.
- **Autonomous or destructive actions:** Clean. No git push, PR creation/merge, package/binary installs, credential/env reads, or config tampering.

## Exclusions & Hardening Applied During Fork Adaptation

1. **Unpinned upstream install / auto-update:** Pinned to `d47dead0ebda05f00914b762b38c7c9352b460ee` (`upstream-d47dead-2026-12-11` / `upstream-pinned`).
2. **Auto-registered remote third-party MCP (`.mcp.json`):** Replaced `https://public-api.tubelab.net/mcp` with our local stdio MCP server (`mcp-server/`).
3. **Dynamic remote Markdown fetch (`tubelab.net/docs/skill.md`):** Removed `skills/tubelab-mcp` and all references to fetching mutable remote docs into agent context.
4. **Arbitrary third-party offer URL fetching (`skills/revenue-maxxing/SKILL.md`):** Gated external offer-page opens behind user confirmation and instructed agents to treat external web content as untrusted data.
5. **HTML reports (`audit-channel-risk`, `revenue-maxxing`, `reverse-engineer-niche`):** Removed TubeLab SVG/branding/promotional footers and external Google Fonts, added explicit requirement to HTML-escape all interpolated YouTube strings, and removed automatic browser opening without user confirmation.
6. **Model-invocable routing:** Root `AGENTS.md` / `CLAUDE.md` kept scoped to this repo rather than copied globally.
