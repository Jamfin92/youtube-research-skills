"""Tests for sponsor, affiliate, product, and service entity extraction."""

from __future__ import annotations

from youtube_research_mcp.sponsors import (
    extract_monetization_entities,
    summarize_channel_monetization,
)


def test_extract_monetization_entities_categorizes_cleanly() -> None:
    desc = """
    Thanks to NordVPN for sponsoring this video! Get 70% off at https://nordvpn.com/creator
    Join my free weekly newsletter: https://acmecreator.beehiiv.com/subscribe
    Join our paid community on Skool: https://www.skool.com/acmecreator
    My camera gear (affiliate): https://amzn.to/3xyz123
    Book a 1-on-1 strategy call: https://calendly.com/acmecreator/audit
    Follow me on X: https://x.com/acmecreator and https://bit.ly/shortlink
    """
    ents = extract_monetization_entities(
        desc,
        channel_handle="@acmecreator",
        channel_title="Acme Creator",
        has_sponsorblock_sponsor=True,
    )
    sponsor_domains = {e["domain"] for e in ents["sponsored"]}
    assert "nordvpn.com" in sponsor_domains
    assert "x.com" not in sponsor_domains
    assert "bit.ly" not in sponsor_domains
    assert "amzn.to" not in sponsor_domains

    assert any(e["domain"] == "amzn.to" for e in ents["affiliate"])
    assert any(e["domain"] == "acmecreator.beehiiv.com" or e["domain"] == "beehiiv.com" for e in ents["newsletter"])
    assert any(e["domain"] == "skool.com" for e in ents["community"])
    assert any(e["domain"] == "calendly.com" for e in ents["services"])

    summary = summarize_channel_monetization([ents])
    assert summary["sponsored"] is True
    assert "sponsored" in summary["methodsDetected"]
    assert "affiliate" in summary["methodsDetected"]
