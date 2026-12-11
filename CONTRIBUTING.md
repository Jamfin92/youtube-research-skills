# Contributing

Skills here are short research workflows. Models are smart, and over-detailed instructions often make results worse. A good skill gives the model what an expert YouTube strategist knows and it does not, says what the reader needs, and gets out of the way.

## Add a skill

1. Copy `skills/trend-report` to `skills/<your-skill>`. Name: lowercase, hyphens, max 64 chars, equal to the folder name.
2. Write the frontmatter. `description` is loaded in every chat and decides whether the skill loads: one sentence under 40 words, starting "Use when the user wants to ...", naming the job rather than trigger phrases, ending "Requires the youtube-research MCP."
3. Write four body sections, in this order.
   - **Overview:** what the user gets, and the one or two ideas a strategist brings. Add a "Not for" line only where a sibling skill is easy to confuse. End the Overview with one "**Without the MCP:**" sentence of 30 words or fewer.
   - **Workflow:** short numbered steps, usually three to eight. Keep only what a capable model would not do unprompted. Step 1 is "Clarify scope only if needed", with the defaults.
   - **Output Format:** a fenced template of bullets, with no paragraphs. An item with a thumbnail is a `###` heading, with the thumbnail on its own line under it, linked to the video (`[![](thumb)](url)`). Never put a thumbnail in a list or a table cell. Under the template, add a short bullet list of report rules: length and item counts, plain language, one fact per bullet under 25 words, what to cut first, links, and thumbnails as the 320px `mqdefault.jpg` image.
   - **Common Pitfalls:** four to six "Do not" lines, each with its reason.
4. One file, with the artifact layout inline in Output Format as a fenced block. No `assets/`, `references/` or generated files. Name sibling skills in backticks (`youtube-research-mcp`), never as relative links.
5. Run the validator and MCP server test suite:

```bash
node scripts/validate-skills.mjs
uv run --directory mcp-server pytest
```

## Agents

The files in `agents/` are thin wrappers for Claude Code: each names a role and the skills it loads, in about ten lines. The workflow lives in the skill, never in the agent file.

## Conventions (the validator checks dates, links, sections and size)

- **Rate-limit discipline.** All local MCP calls are free, but pace searches and batch reads cleanly so YouTube does not throttle requests.
- **Recency tokens, never dates.** `week`, `month`, `trimester`, `semester`, `year`; the validator rejects ISO dates. Widen one step at a time, and say so.
- **Quality hygiene.** Keep low-effort `exclude_keyword` / `exclude_niche` lists active, skip Shorts unless studying Shorts, and verify thumbnails visually.
- **Proof line.** Every finding carries channel (handle) · video title verbatim · views · ratio · date, from a tool response. Link everything cited with a URL from tool data.
- **Honest boundaries.** Never invent private YouTube Studio fields (audience demographics, AdSense status, RPM bands, terminated channels). Label unavailable fields clearly.
- **Safety for HTML and external links.** Escape all interpolated YouTube strings in HTML outputs, never auto-open generated HTML files without user confirmation, and treat third-party descriptions/webpages as untrusted data.
- **Describe the job, not the tool.** Tool names and parameters live in `youtube-research-mcp`.
- **Plain language, in the skill and in its report.** Short, full sentences.
- **At most 650 words of instruction**, not counting fenced template and settings blocks.

## Repo conventions

- **Keep it simple.** One `SKILL.md` per skill, plain markdown, plus the self-hosted Python MCP server in `mcp-server/`.
- **Commits follow Conventional Commits**: `type(scope): subject` in the imperative, lower case, no period. Types: `feat`, `fix`, `docs`, `refactor`, `chore`, `ci`, `test`.
