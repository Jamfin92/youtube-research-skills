"""Security regression tests for YouTube URL validation and SSRF prevention."""

from __future__ import annotations

import pytest

from youtube_research_mcp.models import normalize_channel_ref, parse_video_id


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("UC_x5XG1OV2P6uZZ5FSM9Ttw", ("id", "UC_x5XG1OV2P6uZZ5FSM9Ttw")),
        ("@GoogleDevelopers", ("handle", "@GoogleDevelopers")),
        ("https://www.youtube.com/@GoogleDevelopers/videos", ("handle", "@GoogleDevelopers")),
        ("https://youtube.com/channel/UC_x5XG1OV2P6uZZ5FSM9Ttw/shorts", ("id", "UC_x5XG1OV2P6uZZ5FSM9Ttw")),
        ("https://www.youtube.com/c/GoogleDevelopers", ("url", "https://www.youtube.com/c/GoogleDevelopers")),
        ("https://m.youtube.com/user/GoogleDevelopers", ("url", "https://www.youtube.com/user/GoogleDevelopers")),
    ],
)
def test_normalize_channel_ref_accepts_valid_youtube_inputs(
    raw: str, expected: tuple[str, str]
) -> None:
    assert normalize_channel_ref(raw) == expected


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://127.0.0.1:11434/v1/models",
        "http://169.254.169.254/latest/meta-data/",
        "http://mac-studio.taile8a0f1.ts.net:8080/v1",
        "https://evil-youtube.com/@handle",
        "https://youtube.com.evil.com/channel/UC_x5XG1OV2P6uZZ5FSM9Ttw",
        "https://www.youtube.com:8443/@GoogleDevelopers",
        "https://attacker@www.youtube.com/@GoogleDevelopers",
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "file:///etc/passwd",
    ],
)
def test_normalize_channel_ref_rejects_ssrf_and_non_youtube_urls(bad_url: str) -> None:
    with pytest.raises(ValueError):
        normalize_channel_ref(bad_url)


@pytest.mark.parametrize(
    "bad_video_url",
    [
        "https://evil-youtube.com/watch?v=dQw4w9WgXcQ",
        "https://youtube.com.attacker.tld/watch?v=dQw4w9WgXcQ",
        "https://user@www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://www.youtube.com:8080/watch?v=dQw4w9WgXcQ",
        "ftp://www.youtube.com/watch?v=dQw4w9WgXcQ",
    ],
)
def test_parse_video_id_rejects_spoofed_hosts(bad_video_url: str) -> None:
    with pytest.raises(ValueError):
        parse_video_id(bad_video_url)
