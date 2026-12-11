---
name: reverse-engineer-niche
description: Use when the user wants to reverse engineer a YouTube niche, or a channel's competitors, into a guidelines report of its outliers, winning titles, thumbnails, hooks and scripts, the versions that flop, and video ideas. Requires the youtube-research MCP.
license: MIT
metadata:
  author: self-hosted
  version: "4.1"
  requires: youtube-research-mcp
---

# Reverse Engineer Niche

## Overview

A niche taken apart through 12 to 20 channels, emerging ones first, as a niche guidelines book. Five lenses:

- **Working formats:** a new video must fit the format and length viewers already watch.
- **New and specific:** new enough to stop a scroll, specific enough to feel real: a price, a job, a place.
- **Anchors:** names, brands, tools or terms that tell YouTube which viewers to send.
- **Dead versions:** a winner's promise that flopped.
- **Who can copy it:** anyone, or only someone with its asset: experience, trust, credentials, a skill, fame or budget.

Not for last month's winners (`trend-report`), one channel (`reverse-engineer-channel`) or whether to enter (`niche-validator`).

**Without the MCP:** no automated outlier baselines, similar-channel discovery, monetization extraction, or title formulas, so the report covers only channels you manually gather.

## Workflow

1. Ask once, with any scope question: end with video ideas, for their channel or a new one here?
2. Run the searches below (up to 10 calls, pacing reads sensibly).
3. Verify each channel with `get_channel`: on topic, long videos, right language (`defaultAudioLanguage` catches non-English audio). Keep 12 to 20.
4. Median each channel's last three months of long videos. Winners: top three at twice that or more. Flops: under half, older than a month, trailing neighbours.
5. Fill monetization from description and SponsorBlock detections; mark private YouTube Studio fields (audience demographics, RPM, AdSense) "not available".
6. View every winner's and every flop's thumbnail on contact sheets.
7. Group winners into three to five patterns, each on three or more channels, each winner explained against its channel's normal videos.
8. Count title formulas and thumbnail compositions across winners and flops. Cross-check against `search_trending_formats`.
9. Read the opening 30 seconds (`max_seconds: 45`) of ten or more winners on different channels. A hook formula is a beat order, named to fit any video, shared by two or more channels.
10. Read four to six full winning transcripts from different patterns. Mark each beat and its time. A video formula is a layout two or more share.
11. Pair dead versions with their winners, same channel when you can, with the reason.
12. Count topics, sub-topics and power words: winning titles against flops. Worn out: as common in flops.
13. Note policy risk patterns observed visually in the sample (terminated/lost-ads archives are not public).
14. Blend two patterns into a new angle no sampled video has filmed.
15. Given a channel, find up to three gaps: patterns its competitors win with that it skips.
16. If wanted, run `video-ideation` on these findings for the last chapter. Unanswered: offer it in the closing line.

```jsonc
// One search per line. {niche}: one to three phrasings of one niche. {code}: the user's language.
// Keep published_at_from and default exclude_keyword / exclude_niche filters active.

// Emerging channels beating their subscriber count.
{ "query": ["{niche}"], "language": "{code}", "subscribers_from": 3000, "subscribers_to": 300000, "avg_views_to_subscribers_ratio_from": 1.0, "size": 20 }

// Outliers: small channels' breakouts, breakouts on channels with 30 videos or fewer, then established channels' breakouts.
{ "query": ["{niche}"], "language": "{code}", "video_type": "video", "published_at_from": "trimester", "average_views_ratio_from": 2.0, "subscribers_count_from": 3000, "subscribers_count_to": 300000, "size": 30 }
{ "query": ["{niche}"], "language": "{code}", "video_type": "video", "published_at_from": "trimester", "average_views_ratio_from": 2.0, "channel_video_count_to": 30, "subscribers_count_from": 1000, "size": 30 }
{ "query": ["{niche}"], "language": "{code}", "video_type": "video", "published_at_from": "trimester", "average_views_ratio_from": 1.5, "subscribers_count_from": 300000, "size": 30 }

// Similar channels and their outliers, seeded with the best breakout or the given channel.
{ "related_channel_id": "<channelId>", "subscribers_from": 3000, "size": 20 }
{ "related_channel_id": "<channelId>", "published_at_from": "trimester", "average_views_ratio_from": 2.0, "size": 30 }

// Recurring title formulas extracted from niche outliers.
{ "query": ["{niche}"], "published_at_from": "trimester", "min_matches": 2 }

// Niche cohort summary and sponsor/monetization sampling.
{ "query": ["{niche}"], "sample_size": 20, "subscribers_from": 500 }
{ "query": ["{niche}"], "detection_type": "sponsored", "sample_channels": 12 }
```

## Output Format

One HTML book from this template, style and script unchanged. Repeat or drop page types as the data allows.

```html
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{Niche}: Niche Guidelines</title>
<style>
:root{--paper:#000;--bg:#0e0e0e;--card:#1a1a1a;--fg:#f4f4f4;--mut:#9d9d9d;--line:#2e2e2e;--red:#ff4e42;--pw:min(100vw,177.78vh);--u:calc(var(--pw)/100);color-scheme:dark}
@media(prefers-color-scheme:light){:root{--paper:#e2e2e2;--bg:#fff;--card:#f1f1f1;--fg:#141414;--mut:#666;--line:#e0e0e0;--red:#e3241b;color-scheme:light}}
*{box-sizing:border-box;margin:0;padding:0}
html{background:var(--paper);scroll-snap-type:y mandatory;scrollbar-width:none}
body{background:var(--paper);color:var(--fg);font-family:system-ui,-apple-system,sans-serif;display:flex;flex-direction:column;align-items:center;counter-reset:pg;-webkit-print-color-adjust:exact;print-color-adjust:exact}
a{color:inherit;text-decoration:none}a:hover{text-decoration:underline}
.chapter{display:contents}
.page{position:relative;overflow:hidden;width:var(--pw);height:calc(var(--pw)*.5625);margin-block:calc((100vh - var(--pw)*.5625)/2);padding:calc(var(--u)*3.6) calc(var(--u)*5) calc(var(--u)*5);background:var(--bg);display:flex;flex-direction:column;gap:calc(var(--u)*1.8);scroll-snap-align:center;scroll-snap-stop:always;counter-increment:pg;font-size:calc(var(--u)*1.3);line-height:1.4}
.page::before,.page::after{position:absolute;bottom:calc(var(--u)*1.9);font-size:calc(var(--u)*.85);color:var(--mut);letter-spacing:.04em}
.page::before{content:var(--book) "  ·  " var(--ch);left:calc(var(--u)*5)}
.page::after{content:counter(pg);right:calc(var(--u)*5)}
.k{font-size:calc(var(--u)*.95);font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--mut)}
h1{font-size:calc(var(--u)*6.4);font-weight:800;line-height:1;letter-spacing:-.02em}
h2{font-size:calc(var(--u)*2.7);font-weight:800;line-height:1.1;letter-spacing:-.01em}
.lead{font-size:calc(var(--u)*1.9);font-weight:600;line-height:1.3}
.big{font-size:calc(var(--u)*4.6);font-weight:800;line-height:1}
.mut{color:var(--mut)}
small{font-size:calc(var(--u)*.95)}
.f{font-size:calc(var(--u)*3.1);font-weight:800;line-height:1.3;letter-spacing:-.01em}
mark{background:var(--red);color:#fff;padding:0 .25em;border-radius:.25em;-webkit-box-decoration-break:clone;box-decoration-break:clone}
.fill{flex:1;min-height:0;align-content:space-evenly}
.col.fill{justify-content:space-evenly}
.split{flex:1;min-height:0;display:grid;grid-template-columns:1.2fr 1fr;gap:calc(var(--u)*4);align-items:center}
.col{display:flex;flex-direction:column;gap:calc(var(--u)*1.4);min-width:0}
.g2,.g3{display:grid;gap:calc(var(--u)*1.6);align-content:start}
.g2{grid-template-columns:repeat(2,1fr)}.g3{grid-template-columns:repeat(3,1fr)}
.kv{display:grid;grid-template-columns:auto 1fr;gap:calc(var(--u)*.9) calc(var(--u)*2);align-content:start}
.kv dt{color:var(--mut);font-size:calc(var(--u)*1);font-weight:700;letter-spacing:.1em;text-transform:uppercase;padding-top:.3em}
.v{display:flex;flex-direction:column;gap:calc(var(--u)*.4);font-size:calc(var(--u)*1.05);line-height:1.3;min-width:0;background:var(--card);border-radius:calc(var(--u)*.9);padding:calc(var(--u)*.65)}
.v img,.wall img,.anno img{display:block;width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:calc(var(--u)*.6);background:var(--line)}
.v b,.r{align-self:flex-start;display:inline-block;width:fit-content;background:var(--red);color:#fff;font-weight:800;line-height:1;padding:.2em .4em;border-radius:.35em;white-space:nowrap}
.v b{font-size:calc(var(--u)*1.4)}
.r{font-size:.9em}
.x+b,.x+div>b,.no b,.r.lo{background:var(--bg);color:var(--mut);box-shadow:inset 0 0 0 1px var(--line)}
.v span{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.v small{color:var(--mut)}
.one .v span{-webkit-line-clamp:1}
.tight .col{gap:calc(var(--u)*.8)}.tight .legend,.tight .kv{font-size:calc(var(--u)*1.15)}.tight .legend{gap:calc(var(--u)*.5)}.tight .kv{gap:calc(var(--u)*.6) calc(var(--u)*2)}.one small{font-size:calc(var(--u)*.85)}
.v.h{display:grid;grid-template-columns:calc(var(--u)*14) 1fr;gap:calc(var(--u)*1);align-items:start}
.v.h>div{display:flex;flex-direction:column;gap:calc(var(--u)*.35)}
.v p{font-size:calc(var(--u)*1.05);line-height:1.35}
.vs{flex:1;min-height:0;display:grid;grid-template-columns:repeat(2,minmax(0,calc(var(--u)*36)));justify-content:space-around;align-content:center;gap:calc(var(--u)*5)}
.vs .v{gap:calc(var(--u)*.8);font-size:calc(var(--u)*1.2);padding:calc(var(--u)*1.4)}
.vs .v>div:first-child{display:flex;justify-content:space-between;align-items:center}
.vs .v b{align-self:center;font-size:calc(var(--u)*3.4)}
.x{position:relative;display:block}
.x::after{content:"";position:absolute;inset:0;border-radius:calc(var(--u)*.6);box-shadow:inset 0 0 0 calc(var(--u)*.22) var(--red);background:linear-gradient(to top right,transparent 49.4%,var(--red) 49.4% 50.6%,transparent 50.6%),linear-gradient(to top left,transparent 49.4%,var(--red) 49.4% 50.6%,transparent 50.6%)}
.anno{position:relative}
.anno i{position:absolute;border:calc(var(--u)*.22) solid var(--red);border-radius:calc(var(--u)*.5)}
.anno i::before{content:attr(data-n);position:absolute;left:calc(var(--u)*-.22);top:calc(var(--u)*-.22);background:var(--red);color:#fff;font:800 calc(var(--u)*1)/1 system-ui,-apple-system,sans-serif;padding:calc(var(--u)*.35) calc(var(--u)*.55);border-radius:calc(var(--u)*.4) 0 calc(var(--u)*.4) 0}
.legend{list-style:none;counter-reset:n;display:flex;flex-direction:column;gap:calc(var(--u)*1)}
.legend li{counter-increment:n;display:flex;gap:calc(var(--u)*1);align-items:baseline}
.legend li::before{content:counter(n);flex:none;background:var(--red);color:#fff;font-weight:800;font-size:calc(var(--u)*.9);width:calc(var(--u)*1.8);height:calc(var(--u)*1.8);border-radius:50%;display:grid;place-items:center;transform:translateY(-.1em)}
.beats{display:flex;flex-wrap:wrap;gap:calc(var(--u)*1) calc(var(--u)*3)}
.beats span{position:relative;border:calc(var(--u)*.14) solid var(--line);border-radius:calc(var(--u)*.6);padding:calc(var(--u)*.7) calc(var(--u)*1.2);font-size:calc(var(--u)*1.7);font-weight:700}
.beats span+span::before{content:"→";position:absolute;left:calc(var(--u)*-2.3);color:var(--mut)}
.q{border-left:calc(var(--u)*.2) solid var(--line);padding-left:calc(var(--u)*1.4);display:flex;flex-direction:column;gap:calc(var(--u)*.5)}
.q p{font-size:calc(var(--u)*1.45)}
.q p>b{color:var(--mut);font-size:calc(var(--u)*.85);letter-spacing:.1em;text-transform:uppercase;margin-right:.6em}
.gantt{display:grid;grid-template-columns:auto 1fr;gap:calc(var(--u)*.7) calc(var(--u)*1.6);align-items:center;font-size:calc(var(--u)*1.15)}
.gantt div{position:relative;height:calc(var(--u)*1.5);background:var(--card);border-radius:calc(var(--u)*.3)}
.gantt div i{position:absolute;inset-block:0;left:calc(var(--a)*1%);width:max(calc(var(--u)*.6),calc((var(--b) - var(--a))*1%));background:var(--fg);border-radius:calc(var(--u)*.3)}
.gantt .pay i{background:var(--red)}
.chips{display:flex;flex-wrap:wrap;gap:calc(var(--u)*.8);align-content:start}
.chip{border:calc(var(--u)*.12) solid var(--line);border-radius:calc(var(--u)*.8);padding:calc(var(--u)*.6) calc(var(--u)*1.1);font-size:calc(var(--u)*1.15)}
div.chip>b{background:var(--red);color:#fff;padding:0 .35em;border-radius:.3em;-webkit-box-decoration-break:clone;box-decoration-break:clone}
.chip.worn>b{background:var(--card);color:var(--mut);text-decoration:line-through;box-shadow:inset 0 0 0 1px var(--line)}
.tag{font-size:calc(var(--u)*1.05);font-weight:800;letter-spacing:.14em;text-transform:uppercase}
.no .tag{color:var(--red)}
.t{width:100%;border-collapse:collapse;font-size:calc(var(--u)*1.15)}
.t td,.t th{text-align:left;padding:calc(var(--u)*.65) calc(var(--u)*1.2) calc(var(--u)*.65) 0;border-bottom:calc(var(--u)*.08) solid var(--line);vertical-align:top}
.t th{color:var(--mut);font-size:calc(var(--u)*.85);letter-spacing:.1em;text-transform:uppercase}
.chans{display:grid;grid-template-columns:repeat(4,1fr);gap:calc(var(--u)*.9);align-content:start}
.chans a{background:var(--card);border-radius:calc(var(--u)*.6);padding:calc(var(--u)*.8) calc(var(--u)*1.1);font-size:calc(var(--u)*1);line-height:1.35}
.chans b{display:block;font-size:calc(var(--u)*1.15)}
.chans .av{float:left;margin:calc(var(--u)*.15) calc(var(--u)*.8) 0 0;width:calc(var(--u)*2.6);height:calc(var(--u)*2.6);border-radius:50%;object-fit:cover;background:var(--line)}
.chans .me{box-shadow:inset 0 0 0 calc(var(--u)*.15) var(--fg)}
.cover{justify-content:flex-end}
.cover::before{display:none}
.wall{position:absolute;inset:-12% -6% -12% 22%;display:grid;grid-template-columns:repeat(4,1fr);gap:calc(var(--u)*.8);transform:rotate(-8deg);opacity:.75}
.cover .shade{position:absolute;inset:0;background:linear-gradient(90deg,var(--bg) 34%,transparent 75%),linear-gradient(0deg,var(--bg) 4%,transparent 40%)}
.cover>div:last-child{position:relative;display:flex;flex-direction:column;gap:calc(var(--u)*1.4);max-width:60%}
.divider{justify-content:center}
.divider .n{font-size:calc(var(--u)*13);font-weight:800;line-height:.9;color:transparent;-webkit-text-stroke:calc(var(--u)*.12) var(--mut)}
.divider h1{font-size:calc(var(--u)*7)}
code{font-family:ui-monospace,Menlo,monospace;font-size:.9em;background:var(--card);padding:.1em .4em;border-radius:.3em}
@media screen and (max-width:760px){
:root{--pw:100vw;--u:11px}
html{scroll-snap-type:none}
.page{width:100%;height:auto;min-height:0;margin:0 0 10px;padding:28px 16px 48px}
.page::before{left:16px;bottom:16px}.page::after{right:16px;bottom:16px}
.split,.g2,.g3,.vs{grid-template-columns:1fr}.chans{grid-template-columns:1fr 1fr}.vs{gap:16px}
.cover{min-height:80vh}h1{font-size:42px}.divider h1{font-size:52px}.cover>div:last-child{max-width:none}.wall{inset:-10% -30% 40% -10%}.cover .shade{background:linear-gradient(0deg,var(--bg) 55%,transparent 90%)}
.divider{min-height:60vh}
.beats{padding-left:28px}
}
@page{size:16in 9in;margin:0}
@media print{:root{--pw:16in}html{scroll-snap-type:none}body{display:block}.page{margin:0;break-after:page}}
</style>
</head>
<body style="--book:'{Niche}: Niche Guidelines'">
{CARD: <div class="v"><a href="{video url}"><img src="https://i.ytimg.com/vi/{id}/hqdefault.jpg" alt=""></a><b>{ratio}×</b><a href="{video url}"><span>{title}</span></a><small><a href="{channel url}">{channel}</a> · {views} views · {date}</small></div>
{ratio}: views ÷ the channel's three-month median from step 4, the number that picks winners and flops, on every badge and ratio.
ROW CARD: the same with class="v h", everything after the image link in one <div>, and <p>{why, one line}</p> last when the page asks for it. FLOP: class="x" on the image link crosses it out.
Any other ratio, outside a card: <b class="r">{ratio}×</b>, class="r lo" for a flop's.
PAGE: <section class="page"><p class="k">{Chapter · section}</p><h2>{title}</h2>{body}</section>. Each body below is one page. A page that overflows becomes two pages.}
<div class="chapter" style="--ch:'Cover'">
<section class="page cover">
<div class="wall">{16 winners: <a href="{video url}"><img src="{hqdefault}" alt=""></a>}</div><div class="shade"></div>
<div><p class="k">{Competitors of <a href="{url}">{channel}</a> · }{run date}</p><h1>{Niche}:<br><span class="mut">Niche Guidelines</span></h1>
<p class="lead">What wins, what flops and how to make it, from {n} winners and {n} flops.</p>
<p class="mut">{n} channels: {n} emerging and {n} established · {n} videos cited</p></div>
</section>
</div>
<div class="chapter" style="--ch:'Research'">
<section class="page divider"><p class="n">01</p><h1>Research</h1><p class="lead mut">The niche · Working formats · The channels · Who watches, and how it pays · Outliers · What to avoid · What got similar channels in trouble · Patterns that work</p></section>
{The niche: <div class="split"><div class="col"><p class="lead">{what it is}</p><dl class="kv"><dt>Who watches</dt><dd>{the most common age, gender, income tier and region across the channel hits, as an estimate}</dd><dt>What wins</dt><dd>{with numbers}</dd><dt>Start with</dt><dd>{the pattern to make first, and why}</dd></dl></div><div class="col">{CARD}</div></div>}
{Working formats: the same split. kv: Format, Length, Faceless or on camera ({n} of {n} winners are on faceless channels, from the hits and checked on the thumbnails), Where to differ. Right: <div class="g2">{four CARDs}</div>}
{The channels, h2 "{n} channels: {n} emerging, {n} established": <div class="chans"><a{ class="me" for the given channel} href="{url}"><img class="av" src="{avatar url}" alt=""><b>{channel}</b>{emerging or established} · {subs} subscribers<br><span class="mut">median {views} views · {ratio} per subscriber</span></a></div><p class="mut"><small>Medians cover each channel's last three months of long videos. Left out: {channels and why}.</small></p>}
{Who watches and how it pays, h2 "How this niche earns": <div class="split"><div class="col"><p class="k">Who watches</p><dl class="kv"><dt>Audience</dt><dd>Observed qualitatively from titles, language and comments; YouTube Analytics demographics are not public.</dd></dl></div><div class="col"><p class="k">How it pays</p><dl class="kv"><dt>Ads / RPM</dt><dd>Not available (private to YouTube Studio)</dd><dt>Observed in descriptions</dt><dd><div class="chips">{one per detected method (sponsors, affiliate, product, course, newsletter, community, services): <div class="chip"><b>{method}</b> · {n} channels</div>}</div></dd></dl></div></div><p class="mut"><small>Monetization methods counted from public video descriptions and SponsorBlock across {n} sampled channels.</small></p>}
{Outliers, two pages of six: <div class="g2 fill">{ROW CARDs with why}</div><p class="mut"><small>{n} of {n} are also outliers against their channel's whole list by computed ratio. The rest are recent wins only: {titles}.</small></p>}
{What to avoid: <p class="lead">{what the flops share}</p><div class="g2 fill">{six FLOP ROW CARDs with why}</div>}
{Policy risk note: <p class="lead">Terminated channels and private lost-AdSense dates are not available from public YouTube. Note any repetitive or low-effort patterns observed visually in the sample.</p>}
{One page per pattern, h2 = its name: <p class="mut">{n} winners on {n} channels</p><div class="split"><div class="col"><dl class="kv">{Angle, New and specific, Title (formula, slots in <mark>[ ]</mark>), Thumbnail (composition name), Hook (formula name), Script (video formula name, only when read), Who can copy}</dl></div><div class="col">{three ROW CARDs}</div></div>}
</div>
<div class="chapter" style="--ch:'Packaging'">
<section class="page divider"><p class="n">02</p><h1>Packaging</h1><p class="lead mut">Anatomy of an outlier · Title formulas · Winning words · Thumbnail design</p></section>
{Anatomy of an outlier: <div class="split"><div class="col">{ANNOTATED}</div><div class="col"><p class="f">{its title, the slots in <mark></mark>}</p><p class="mut">{channel · views · date · ratio}</p><dl class="kv">{In the title, In the picture, Always}</dl></div></div>}
{ANNOTATED, boxing what matters on one real thumbnail (face, payout screen, amount, arrow), in percent of the image: <a class="anno" href="{video url}"><img src="{hqdefault}" alt=""><i data-n="1" style="left:{x}%;top:{y}%;width:{w}%;height:{h}%"></i></a><ol class="legend"><li>{what box 1 holds, <strong>words on it</strong>}</li></ol>}
{One page per title formula, no h2: <p class="f">"{formula, slots in <mark>[ ]</mark>}"</p><div class="split"><div class="col"><p><span class="big">{n}</span> winners on {n} channels</p><p><span class="big">{n}</span> flops</p><p class="mut">{Rising across YouTube: {n} videos use it, {ratio}× on average, use up 10% or more · click triggers: {triggers} | Seen in this niche only}</p></div><div class="col">{three ROW CARDs}</div></div>}
{More formulas, four a page: <div class="g2 fill"><div class="col"><p class="lead">"{formula}"</p><p class="mut">{counts}</p>{ROW CARD}</div></div>}
{Worn out, two a page: <div class="col"><p class="lead">"{formula}"</p><p class="mut">{counts}</p><div class="g2">{winner ROW CARD}{FLOP ROW CARD}</div></div>}
{Winning words: <div class="g3 fill"><div class="col" style="grid-column:span 2"><p class="k">Win</p><div class="g2">{CHIPs}</div></div><div class="col"><p class="k">Worn out: as common in flops</p><div class="chips">{CHIPs with class="chip worn"}</div></div></div>
CHIP: <div class="chip"><b>{word or topic}</b> · {n} winners, {n} channels, {n} flops<br><small class="mut">e.g. <a href="{video url}">{title}</a> · <b class="r">{ratio}×</b></small></div>}
{One page per thumbnail composition, h2 = its name: <p class="mut">{n} winners on {n} channels · {n} flops</p><div class="split tight"><div class="col">{ANNOTATED, legend moved right}<small class="mut">{proof}</small></div><div class="col">{legend}<dl class="kv"><dt>Text and colour</dt><dd>..</dd><dt>Why it likely works</dt><dd>..</dd></dl><div class="g2 one">{two CARDs}</div></div></div>}
</div>
<div class="chapter" style="--ch:'Storytelling'">
<section class="page divider"><p class="n">03</p><h1>Storytelling</h1><p class="lead mut">Hook formulas · Video formulas</p></section>
{One page per hook formula, h2 = its name: <p class="mut">{n} of {n} openings read, on {n} channels · the first {n} seconds · Who can copy: {..}</p><div class="beats"><span>{beat}</span><span>{beat}</span></div><div class="g2 fill"><div class="q"><small><a href="{video url}&amp;t=0s">{title}</a> · {channel · views · date · ratio}</small><p><b>{Beat}</b>"{its words}"</p></div></div>}
{One page per video formula, h2 = its name: <p class="mut">{n} of {n} scripts read</p><div class="split"><div class="col"><div class="gantt"><span><strong>{Beat: Hook, Setup, Re-hook, Stakes increase, Peak, Twist or Payoff}</strong> <span class="mut">{what happens}</span></span><div{ class=pay on the main payoff}><i style="--a:{start %};--b:{end %}"></i></div><span></span><span class="mut" style="display:flex;justify-content:space-between;font-size:.8em"><span>0%</span><span>50%</span><span>100% of the runtime</span></span></div></div><div class="col"><dl class="kv">{Main payoff, What repeats, Example: linked title, its stats and length}</dl><div class="chips"><a class="chip" href="{video url}&amp;t={s}s"><b>{m:ss}</b> {beat}</a></div></div></div>}
</div>
<div class="chapter" style="--ch:'Learnings'">
<section class="page divider"><p class="n">04</p><h1>Learnings</h1><p class="lead mut">Do's and don'ts · New angles{ · Gaps to win}</p></section>
{One page per pair, h2 = the lesson: <div class="vs"><div class="v yes"><div><span class="tag">✓ Do</span><b>{ratio}×</b></div><a href="{video url}"><img src="{hqdefault}" alt=""></a><a href="{video url}"><span>{title}</span></a><small>{channel · views · date}</small></div><div class="v no">{the dead version, the same with ✕ Don't and class="x" on its image link}</div></div><p class="lead">{the reason}</p>}
{One page per new angle, two patterns blended, h2 = the angle: <div class="split"><div class="g2"><div class="col"><p class="k">{pattern}</p>{CARD}</div><div class="col"><p class="k">+ {pattern}</p>{CARD}</div></div><div class="col"><dl class="kv">{New angle, Why it should work, Filmed yet? (not in the {n} videos counted)}</dl></div></div>}
{Given a channel: one page per gap, h2 = the gap: <div class="split"><div class="g2">{two competitor CARDs}</div><div class="col"><dl class="kv">{Their proof, Why it fits}</dl></div></div>. Then a page "Overall": kv of Copy, Avoid, Position, each <span class="lead"></span>.}
</div>
<div class="chapter" style="--ch:'Video ideas'">
{Only after video-ideation ran.}
<section class="page divider"><p class="n">05</p><h1>Video ideas</h1><p class="lead mut">{how many ideas, for whom, from what}</p></section>
{Overview: <table class="t"><tr><th>#</th><th>Idea</th><th>From</th><th>Potential</th><th>Fit</th></tr></table>}
{One page per idea, h2 = "{title}". Each takes a title formula, composition and hook from this report: <div class="split"><div class="col"><dl class="kv">{From, Title formula, Thumbnail (composition: its parts for this video), Hook (formula: its beats for this video), Avoids (linked dead version, ratio, why), Potential · Fit}</dl></div><div class="col"><p class="k">Proof</p>{CARD}</div></div>}
<section class="page"><p class="k">Next steps</p><h2>What to run next</h2><div class="col fill"><div><p><code>{skill}</code> <strong>{what to do}</strong></p><p class="mut">"{a prompt to paste, [brackets] for what the user fills in}"</p></div></div></section>
</div>
<script>
const P=[...document.querySelectorAll('.page')];
addEventListener('keydown',e=>{const d={ArrowRight:1,ArrowDown:1,PageDown:1,ArrowLeft:-1,ArrowUp:-1,PageUp:-1}[e.key];if(!d||innerWidth<=760)return;e.preventDefault();const m=scrollY+innerHeight/2,i=P.findIndex(p=>p.offsetTop+p.offsetHeight>m);(P[i+d]||P[i]).scrollIntoView({behavior:'smooth',block:'center'})});
</script>
</body>
</html>
```

- File: save `reverse-engineer-niche-{niche-slug or handle}.html` (ask before opening). HTML-escape all interpolated YouTube strings. Chat: top finding and file.
- Plain, short language, with causes stated as likely. One idea and a few lines per page.
- Link every video, channel and moment from the data.
- Spell formulas and compositions out where used, never by page number.

## Common Pitfalls

- Do not call one channel's hits a pattern. One viral video proves the idea, not the channel.
- Do not sell a pattern seen only on established channels to a new channel. It may ride on trust.
- Do not say why a channel was terminated or lost ads. The data does not show why.
