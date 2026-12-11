---
name: title-formulas
description: Use when the user wants titles or title formulas for a YouTube video or topic, or a title rewrite. Requires the youtube-research MCP.
license: MIT
metadata:
  author: self-hosted
  version: "5.1"
  requires: youtube-research-mcp
---

# Title Formulas

## Overview

Titles the user can publish, each built on a proven formula, followed by the formulas used. A formula is proven when current outliers in the niche, or the channel's own wins, use it. A formula with no results in the niche is untested. If the user has no video in mind, lead with the formulas and treat the titles as examples.

**Without the MCP:** no live outlier baselines, extracted title formulas, click triggers, or peer outliers to prove a formula works in this niche.

## Workflow

1. Clarify scope only if needed: the topic or draft title, and what the channel can truthfully claim.
2. Collect formulas from three sources. First, extract recurring formulas in the topic with `search_trending_formats` and note each one's click triggers and average ratio. Second, search outliers in this niche and work out the formula behind each winning title, meaning its repeated shape with the slots marked. Third, search outliers of channels similar to the user's, seeded with the channel. With no channel, use outliers in one or two neighbouring niches whose viewers are the same kind of people, such as NFL fans for a soccer channel.
3. Label each formula. It is proven when an outlier in this niche or one of the channel's own wins uses it. A formula from a similar channel or a neighbouring niche stays untested here until an outlier in this niche uses it. Use about five searches in total, and reuse outliers already found in this conversation before searching again.
4. Write each title in the channel's own voice.
5. If the user wants a thumbnail too, finish the titles first. Then follow `thumbnail-concepts` for the chosen title.

## Output Format

```markdown
# ✍️ Titles: {topic or draft title}

- **Use:** "{best title}" · {why, with numbers}
- **Can claim:** {what the channel can truthfully say}

1. **{Title}**
   - **Formula:** {formula} · {its click triggers}
   - **Proof:** [{channel}]({url}) · [{title}]({video url}) · {views, ratio, date}, or "🧪 untested here"

| Formula | Source | Videos | Avg ratio | Example (link) | ✅ Proven or 🧪 untested here |
|---|---|---:|---:|---|---|
```

- Length: about 650 words. Eight titles with at most three untested, then five or six formulas.
- Language: plain words and short, complete sentences. Nothing compressed.
- Bullets: one fact each, under 25 words, except quotes and verbatim titles. No extra sections or bullets.
- If it runs long, cut whole items. Never cut proof, and never squeeze sentences.
- Links: link every video, channel, moment, brand and offer you cite, built from IDs, handles and links in the data. Never guess one.
- Own videos: when the proof is the channel's own video, the linked title is enough.

## Common Pitfalls

- Do not search without `published_at_from` and default low-effort `exclude_keyword` filters, or the results fill with noise.
- Do not write a title over 60 characters, or one that claims what the channel cannot back up.
- Do not fill a slot with what the creator is proud of. Fill it with what the viewer wants.
- Do not reword a formula's wildcard `pattern` when you pass it as `title_pattern` to `search_outliers`. The match breaks.
- Do not claim a global growth percentage for a formula unless local historical snapshots show it.
- Do not carry a formula from a niche whose audience is different. A formula that wins with gamers may not win with gardeners.
