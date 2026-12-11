---
name: niche-finder
description: Use when the user wants new YouTube niche ideas, an untapped or faceless channel idea, or to twist or combine niches, ranked by opportunity. Requires the youtube-research MCP.
license: MIT
metadata:
  author: self-hosted
  version: "5.1"
  requires: youtube-research-mcp
---

# Niche Finder

## Overview

The product is new channel ideas, not a list of channels that already exist. Start from a deep sample of channels that are breaking out or already earning. Then bend what works: twist a format, merge two formats, or carry a format to an audience or topic where it is missing.

**Without the MCP:** no channel discovery filtered by views-to-subscribers ratio, median views, or outlier checks, so ideas default to already-famous channels.

## Workflow

1. Clarify scope only if needed. Ask for 1 to 3 seed topics or interests if none were named (open discovery without a query searches only your local SQLite index). If the user names a language, pass it as `language`.
2. Run both channel search presets below across 2 to 3 topic angles. Page with `from_offset` if needed.
3. From the sample, pick high-quality channels with a clear, repeatable format. Read the best ones with `get_channel` (which also inspects recent descriptions for monetization entities). Fetch and view their thumbnails, and say so if one fails to load.
4. Turn them into new niches with one of the three moves in the Overview.
5. For each idea, note one way it could earn beyond AdSense, such as sponsors, affiliates, a product or a community, based on description and SponsorBlock detections on the parent channels.
6. Rank the best 10 by opportunity, audience value, money and originality. Check the top 3 with one `search_outliers` call each over the last year. Count how many returned results closely match the idea. When a checked idea is crowded, rank it lower and check the next idea, up to five checks in all. Say so for any top-3 idea left unchecked.

Breakout channels beating their size:

```json
{ "query": ["{topic}"], "joined_date_from": "year", "avg_views_to_subscribers_ratio_from": 1.0,
  "average_views_from": 10000, "subscribers_from": 100, "sort_by": "ratio", "size": 20, "from_offset": 0,
  "exclude_niche": ["music", "song", "lofi", "movies", "lingerie", "haul", "kids", "news", "politics", "asmr"] }
```

Established channels with strong median demand:

```json
{ "query": ["{topic}"], "median_views_from": 15000, "subscribers_from": 1000,
  "videos_count_from": 10, "sort_by": "views", "size": 20, "from_offset": 0,
  "exclude_niche": ["music", "song", "lofi", "movies", "lingerie", "haul", "kids", "news", "politics", "asmr"] }
```

## Output Format

```markdown
# 🧩 Niche Ideas: {topic or "open discovery"}

- **Best idea:** {one sentence}
- **Sample:** {n} channels from {n} pages

## 🏆 Ranking
Scores are judgment calls: High, Medium or Low.

| # | Idea | Opportunity | Audience value | Money | Originality |
|---|---|---|---|---|---|

## 💡 Ideas

### 1. {Idea}

[![]({parent video thumbnail})]({video url})

- **What it is:** {one sentence on the idea and its audience}
- **Bent from:** [{channel}]({url}), {the move, in a few words}
- **Proof:** [{title}]({video url}) · {views, ratio, date}
- **Audience:** {who watches, observed qualitatively from parent topics and comments; demographics are private to YouTube Studio}
- **Audience already watches:** [{channel}]({url}) · [{title}]({video url}) · {views, ratio, date}
- **Earns beyond AdSense:** {one sentence; say "AdSense only so far" when the parents show nothing else}
- **Open check:** {top 3 only: how many returned results match the idea, with the closest one linked; leave this bullet out for the rest}
- **Title formula and first video:** {template}, for example "{first title}"
```

- Length: about 1,800 words. Ten ideas, best first.
- Language: plain words and short, complete sentences. Nothing compressed.
- Bullets: one fact each, under 25 words, except quotes and verbatim titles. No extra sections or bullets.
- If it runs long, cut whole items. Never cut proof, and never squeeze sentences.
- Links: link every video, channel, moment, brand and offer you cite, built from IDs, handles and links in the data. Never guess one.
- Thumbnails: use the 320px `mqdefault.jpg` image, on its own line under the heading, linked to the video.

## Common Pitfalls

- Do not drop `exclude_niche` from a preset, or results fill with low-effort videos.
- Do not trust ratios from channels with almost no subscribers, or huge views with almost no likes, which are usually paid. Check the title, thumbnail, and `defaultAudioLanguage`.
- Do not trust a parent channel's numbers alone. Inspect thumbnails and transcripts to spot AI-made or tiny channels, and say what the parent is.
- Do not move a format to a new audience on words alone. The audience must already watch the topic.
- Do not suggest reupload, compilation or AI filler niches without warning that YouTube often demonetizes them.
