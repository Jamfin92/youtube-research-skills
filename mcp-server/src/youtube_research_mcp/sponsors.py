"""Sponsor, affiliate, product, and service detection from descriptions & SponsorBlock."""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any
from urllib.parse import urlparse

URL_RE = re.compile(r"https?://[^\s<>\"')\]}]+", re.IGNORECASE)

# Domains ignored when identifying external sponsor brands
GENERIC_PLATFORMS: frozenset[str] = frozenset(
    {
        "youtube.com",
        "youtu.be",
        "google.com",
        "docs.google.com",
        "forms.gle",
        "twitter.com",
        "x.com",
        "instagram.com",
        "tiktok.com",
        "facebook.com",
        "linkedin.com",
        "reddit.com",
        "discord.gg",
        "discord.com",
        "twitch.tv",
        "spotify.com",
        "podcasts.apple.com",
        "open.spotify.com",
        "github.com",
        "wikipedia.org",
        "en.wikipedia.org",
        "imdb.com",
        "linktr.ee",
        "beacons.ai",
        "bio.link",
        "campsite.bio",
        "bit.ly",
        "tinyurl.com",
        "t.co",
        "goo.gl",
        "ow.ly",
        "rb.gy",
        "geni.us",
        "shrsl.com",
        "sjv.io",
        "pxf.io",
        "go.skimresources.com",
        "howl.me",
        "rstyle.me",
    }
)

AFFILIATE_DOMAINS: frozenset[str] = frozenset(
    {
        "amazon.com",
        "amzn.to",
        "amzn.eu",
        "amazon.co.uk",
        "amazon.ca",
        "amazon.de",
        "bhphotovideo.com",
        "adorama.com",
        "kit.co",
        "epidemicsound.com",
        "artlist.io",
        "tubebuddy.com",
        "vidiq.com",
        "partnerstack.com",
        "impact.com",
        "shareasale.com",
        "clickbank.net",
    }
)

PRODUCT_PLATFORM_DOMAINS: frozenset[str] = frozenset(
    {
        "gumroad.com",
        "stan.store",
        "patreon.com",
        "ko-fi.com",
        "buymeacoffee.com",
        "kajabi.com",
        "teachable.com",
        "thinkific.com",
        "podia.com",
        "skool.com",
        "circle.so",
        "whop.com",
        "substack.com",
        "beehiiv.com",
        "convertkit.com",
        "kit.com",
        "shopify.com",
        "fourthwall.com",
        "teespring.com",
        "spring.com",
        "etsy.com",
        "udemy.com",
        "skillshare.com",
        "maven.com",
    }
)

SERVICE_PLATFORM_DOMAINS: frozenset[str] = frozenset(
    {
        "calendly.com",
        "cal.com",
        "acuityscheduling.com",
        "savvycal.com",
        "typeform.com",
        "tally.so",
    }
)

SPONSOR_CONTEXT_RE = re.compile(
    r"(sponsor(?:ed|ship)?|thanks to|brought to you by|partner(?:ed|ship)?|use (?:my )?(?:code|link)|% off|free trial|check out .* at|head to|go to)",
    re.IGNORECASE,
)

AFFILIATE_CONTEXT_RE = re.compile(
    r"(affiliate|commission|my gear|gear i use|equipment|amazon|kit\.co|referral|ref=|\baff\b|\butm_source=)",
    re.IGNORECASE,
)

PRODUCT_CONTEXT_RE = re.compile(
    r"(my (?:course|book|newsletter|community|merch|store|shop|template|guide|app|tool|program|membership)|join (?:my|our|the) (?:newsletter|community|course|waitlist|discord)|free (?:guide|download|checklist|ebook|template))",
    re.IGNORECASE,
)

SERVICE_CONTEXT_RE = re.compile(
    r"(book a call|work with (?:me|us)|consulting|coaching|agency|hire (?:me|us)|1-on-1|advisory|audit)",
    re.IGNORECASE,
)

DONATION_CONTEXT_RE = re.compile(
    r"(patreon|ko-fi|buy me a coffee|support the channel|donate|tip jar)",
    re.IGNORECASE,
)

NEWSLETTER_DOMAINS: frozenset[str] = frozenset({"substack.com", "beehiiv.com", "convertkit.com", "kit.com"})
COMMUNITY_DOMAINS: frozenset[str] = frozenset({"skool.com", "circle.so", "patreon.com", "whop.com"})
COURSE_DOMAINS: frozenset[str] = frozenset({"kajabi.com", "teachable.com", "thinkific.com", "podia.com", "udemy.com", "maven.com"})


def root_domain(url: str) -> str | None:
    """Return normalized lowercase domain without www. prefix."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    host = (parsed.netloc or "").lower().split(":")[0].strip(".")
    if not host or "." not in host:
        return None
    if host.startswith("www."):
        host = host[4:]
    return host


def brand_name_from_domain(domain: str) -> str:
    """Convert a domain like 'nordvpn.com' or 'drinkag1.com' into a clean brand label."""
    parts = domain.split(".")
    # Strip common subdomains
    if len(parts) >= 3 and parts[0] in {"go", "get", "try", "shop", "app", "join", "learn", "my", "store"}:
        core = parts[1]
    elif len(parts) >= 3 and parts[-2] in {"co", "com", "org", "net"}:
        core = parts[-3]
    else:
        core = parts[0]
    cleaned = re.sub(r"[-_]+", " ", core).strip()
    return cleaned.title() if cleaned else domain


def extract_monetization_entities(
    description: str,
    *,
    channel_handle: str | None = None,
    channel_title: str | None = None,
    has_sponsorblock_sponsor: bool = False,
) -> dict[str, list[dict[str, Any]]]:
    """Extract categorized monetization entities from a YouTube video description.

    Returns dict with keys:
      sponsored, affiliate, product, services, newsletter, community, course, donation
    """
    categories: dict[str, list[dict[str, Any]]] = {
        "sponsored": [],
        "affiliate": [],
        "product": [],
        "services": [],
        "newsletter": [],
        "community": [],
        "course": [],
        "donation": [],
    }
    if not description:
        return categories

    handle_slug = re.sub(r"[^a-z0-9]", "", (channel_handle or "").lower())
    title_slug = re.sub(r"[^a-z0-9]", "", (channel_title or "").lower())

    seen_by_cat: dict[str, set[str]] = defaultdict(set)
    lines = description.splitlines()

    for idx, line in enumerate(lines):
        urls = URL_RE.findall(line)
        if not urls:
            continue
        # Surrounding context window (previous line, current line, next line)
        ctx_lines = lines[max(0, idx - 1) : min(len(lines), idx + 2)]
        context = " ".join(ctx_lines)

        for raw_url in urls:
            url = raw_url.rstrip(".,;:!?)")
            domain = root_domain(url)
            if not domain:
                continue

            domain_slug = re.sub(r"[^a-z0-9]", "", domain.split(".")[0].lower())
            is_creator_own_domain = bool(
                (handle_slug and len(handle_slug) >= 4 and handle_slug in domain_slug)
                or (title_slug and len(title_slug) >= 4 and title_slug in domain_slug)
            )
            is_generic = domain in GENERIC_PLATFORMS or any(
                domain.endswith("." + g) for g in GENERIC_PLATFORMS
            )

            entity = {
                "name": brand_name_from_domain(domain),
                "domain": domain,
                "website": f"https://{domain}",
                "url": url,
                "contextSnippet": line.strip()[:180],
            }

            # Classify creator-owned / product / newsletter / community / course / donation links
            if domain in NEWSLETTER_DOMAINS or (
                is_creator_own_domain and re.search(r"newsletter|subscribe|digest", context, re.I)
            ):
                if domain not in seen_by_cat["newsletter"]:
                    seen_by_cat["newsletter"].add(domain)
                    categories["newsletter"].append(entity)

            if domain in COMMUNITY_DOMAINS:
                if domain not in seen_by_cat["community"]:
                    seen_by_cat["community"].add(domain)
                    categories["community"].append(entity)

            if domain in COURSE_DOMAINS or (
                is_creator_own_domain and re.search(r"course|academy|bootcamp|masterclass", context, re.I)
            ):
                if domain not in seen_by_cat["course"]:
                    seen_by_cat["course"].add(domain)
                    categories["course"].append(entity)

            if domain in {"patreon.com", "ko-fi.com", "buymeacoffee.com"} or DONATION_CONTEXT_RE.search(context):
                if domain not in seen_by_cat["donation"] and not is_generic:
                    seen_by_cat["donation"].add(domain)
                    categories["donation"].append(entity)

            if domain in SERVICE_PLATFORM_DOMAINS or SERVICE_CONTEXT_RE.search(context):
                if not is_generic and domain not in seen_by_cat["services"]:
                    seen_by_cat["services"].add(domain)
                    categories["services"].append(entity)

            if domain in PRODUCT_PLATFORM_DOMAINS or is_creator_own_domain or PRODUCT_CONTEXT_RE.search(context):
                if not is_generic and domain not in seen_by_cat["product"]:
                    seen_by_cat["product"].add(domain)
                    categories["product"].append(entity)

            # Affiliate detection
            has_aff_param = bool(
                re.search(r"[?&](ref|aff|affiliate|via|tag|partner|coupon|promo)=", url, re.I)
            )
            if domain in AFFILIATE_DOMAINS or has_aff_param or AFFILIATE_CONTEXT_RE.search(context):
                if not is_generic and not is_creator_own_domain and domain not in seen_by_cat["affiliate"]:
                    seen_by_cat["affiliate"].add(domain)
                    categories["affiliate"].append(entity)

            # Sponsor detection (strict: real brand domain, not generic/creator-own/product-platform)
            is_product_platform = domain in PRODUCT_PLATFORM_DOMAINS or domain in SERVICE_PLATFORM_DOMAINS
            has_sponsor_cue = bool(SPONSOR_CONTEXT_RE.search(context))
            # Also treat top-of-description non-generic brand URL with SponsorBlock sponsor segment as sponsor
            is_top_sponsorblock_brand = has_sponsorblock_sponsor and idx < 10 and not is_creator_own_domain

            if (
                not is_generic
                and not is_creator_own_domain
                and not is_product_platform
                and domain not in AFFILIATE_DOMAINS
                and (has_sponsor_cue or is_top_sponsorblock_brand)
            ):
                if domain not in seen_by_cat["sponsored"]:
                    seen_by_cat["sponsored"].add(domain)
                    categories["sponsored"].append(entity)

    return categories


def summarize_channel_monetization(
    video_entities: list[dict[str, list[dict[str, Any]]]],
) -> dict[str, Any]:
    """Aggregate monetization detections across multiple videos on one channel."""
    merged: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for ve in video_entities:
        for cat, items in ve.items():
            for item in items:
                dom = item["domain"]
                if dom not in merged[cat]:
                    merged[cat][dom] = dict(item)

    detections = {cat: {"entities": list(doms.values())} for cat, doms in merged.items() if doms}
    methods = sorted(detections.keys())
    return {
        "methodsDetected": methods,
        "sponsored": bool(merged["sponsored"]),
        "detections": detections,
        "source": "public_descriptions_and_sponsorblock",
    }
