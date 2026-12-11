---
name: creator-prospecting
description: Use when the user wants to find YouTube creators to sponsor for a product or business, scored by how well their audience matches the buyer. Requires the youtube-research MCP.
license: MIT
metadata:
  author: self-hosted
  version: "6.0"
  requires: youtube-research-mcp
---

# Creator Prospecting

## Overview

A scored prospect list of YouTube creators worth sponsoring for one product. A brand pays for views by the right people, not for subscribers. Judge reach by median views, and fit by how closely the audience's country, age, gender and income match the buyer.

Not for a creator looking for sponsors (`sponsor-prospecting`).

**Without the MCP:** no median-view baselines, SponsorBlock/description sponsor detection, or steady-views filtering, so lists rank by raw subscribers.

## Workflow

1. Clarify scope only if needed: the product, the buyer, and any budget.
2. Start with `search_outliers` on the topics the buyer watches to find active prospects. Then run `search_channels` on those niche words to compare median views and views-to-subscribers ratios. YouTube Analytics audience demographics are private, so judge audience fit qualitatively from who the channel serves (titles, language, About text, comments) and mark demographics "not available".
3. Keep two pools. Channels that already take sponsors (detected in descriptions or SponsorBlock) are proven, and their sponsors show what sells to this audience. One tied to a competing product has little room left; say so. Channels with strong topic fit and no sponsor yet are cheaper and more open.
4. Read each shortlisted channel with `get_channel`: its median views (last ten long videos, skipping any under a week old), upload rhythm, variation coefficient (how steady its views are), sponsor mentions in recent descriptions, and a public contact path from its About or descriptions. View the thumbnail of each video you feature, and say if one fails.
5. Score each prospect from 1 to 5 on audience/buyer fit (counted double), topic fit, reach, steady views, sponsor room (none yet, some, or crowded), brand safety (judged from titles, thumbnails, and transcripts) and contact path. Rank by total. Drop any prospect whose language or regional focus clearly misses the buyer's market.
6. Estimate a cost band per sponsored video from median views. Unless the user gives a rate, assume 20 to 40 dollars per 1,000 views, and note small channels often set a minimum fee above it.

## Output Format

```markdown
# 🎯 Creator Prospects: {product}

- **Best fit:** {channel, and why in one sentence}
- **Buyer:** {the audience searched for}
- **Budget:** {if given, and how the top picks fit inside it}

## 🏆 Prospects

Median views come from each channel's last {n} long videos. Audience fields are estimates.

| Channel (link) | Subs | Median views | Audience (estimate) | Sponsors now (competitors marked) | Fit (total score) | Contact |
|---|---:|---:|---|---|---:|---|

## ✅ Best Fits

### 1. [{channel}]({url})

[![]({thumbnail of a recent strong video})]({video url})

- **Why it fits:** {one sentence}
- **Proof:** [{title}]({video url}) · {views, ratio, date}
- **Brand safety:** {observed quality from thumbnails/titles/transcripts; AdSense status not available}
- **Sponsors now:** {linked brands, or "none found"; say if one is a competitor of the product}
- **Outreach angle:** {one sentence the brand could open with, tied to a specific video}
- **Estimated cost:** {band per sponsored video, labelled as an estimate}

## 📋 CSV

~~~csv
channel,url,subscribers,median_views,audience,sponsors_now,fit_score,contact
~~~
```

- Length: about 900 words, not counting the CSV. 10 to 15 prospects in the table, best first, and the top 3 to 5 as blocks.
- Language: plain words and short, complete sentences. Nothing compressed.
- Bullets: one fact each, under 25 words, except quotes and verbatim titles. No extra sections or bullets.
- If it runs long, cut whole items, never proof.
- Links: link every video, channel, moment, brand and offer you cite, built from IDs, handles and links in the data. Never guess one.
- Thumbnails: use the 320px `mqdefault.jpg` image, on its own line under the heading, linked to the video.

## Common Pitfalls

- Do not search without default low-effort `exclude_keyword` / `exclude_niche` filters, or set `published_at_from` on `search_channels` unless looking specifically for brand-new channels.
- Do not present audience estimates as facts. Ask the creator for an analytics screenshot before paying.
- Do not trust the language tag for the audience's country. It can call a Hindi or Urdu video English.
- Do not list made-for-kids channels, dormant channels (no upload in about a month), or channels whose views swing wildly.
- Do not publish private contact details. Use only what the channel shows publicly.
- Do not trust the sponsor flag alone. It misses some sponsors and flags others wrongly, so check the descriptions.
