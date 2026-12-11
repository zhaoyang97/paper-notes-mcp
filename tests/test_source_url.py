"""Unit coverage for the canonical-URL builder, including the English
(en.papernotes.org) language branch that the zh-only fixtures never exercise.
"""

from __future__ import annotations

from paper_notes_mcp.services.source_url import (
    build_area_url,
    build_note_url,
    build_venue_url,
    url_from_filepath,
)


def test_build_note_url_zh_and_en():
    assert build_note_url("CVPR2025", "llm_agent", "foo") == (
        "https://papernotes.org/CVPR2025/llm_agent/foo/"
    )
    assert build_note_url("CVPR2025", "llm_agent", "foo", lang="en") == (
        "https://en.papernotes.org/CVPR2025/llm_agent/foo/"
    )


def test_url_from_filepath_strips_md_and_handles_lang():
    assert url_from_filepath("CVPR2025/llm_agent/foo.md") == (
        "https://papernotes.org/CVPR2025/llm_agent/foo/"
    )
    assert url_from_filepath("CVPR2025/llm_agent/foo.md", lang="en") == (
        "https://en.papernotes.org/CVPR2025/llm_agent/foo/"
    )


def test_url_from_filepath_backslashes_and_nested_slug():
    # Windows-style separators normalise; slug may itself contain slashes.
    assert url_from_filepath("CVPR2025\\llm_agent\\foo.md") == (
        "https://papernotes.org/CVPR2025/llm_agent/foo/"
    )
    assert url_from_filepath("V/area/deep/slug.md") == (
        "https://papernotes.org/V/area/deep/slug/"
    )


def test_url_from_filepath_short_path_fallback():
    # Fewer than 3 segments → fallback branch attaches as-is under the base.
    assert url_from_filepath("loose", lang="en") == "https://en.papernotes.org/loose/"


def test_build_venue_and_area_urls_en():
    assert build_venue_url("CVPR2025", lang="en") == "https://en.papernotes.org/CVPR2025/"
    assert build_area_url("CVPR2025", "llm_agent", lang="en") == (
        "https://en.papernotes.org/CVPR2025/llm_agent/"
    )
