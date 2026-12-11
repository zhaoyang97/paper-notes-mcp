"""Resource handler tests — verify the adaptive-SEO Source line is prepended."""

from __future__ import annotations

from paper_notes_mcp.resources.note import read_note_impl
from paper_notes_mcp.resources.topic import read_topic_impl
from paper_notes_mcp.resources.venue import read_venue_impl


def test_note_resource_prepends_source_line():
    body = read_note_impl("CVPR2025", "llm_agent", "anchor_gui_agent", lang="zh")
    lines = body.splitlines()
    assert lines, "non-empty body expected"
    assert lines[0].startswith("> Source: https://papernotes.org/CVPR2025/llm_agent/anchor_gui_agent/"), \
        f"first line was: {lines[0]!r}"


def test_note_resource_unknown_slug_returns_helpful_stub():
    body = read_note_impl("CVPR2025", "llm_agent", "no_such_note", lang="zh")
    assert "> Source: https://papernotes.org/CVPR2025/llm_agent/no_such_note/" in body
    assert "Note not found" in body


def test_note_resource_idempotent_on_double_read():
    """Re-reading should not double-prepend the Source line."""
    b1 = read_note_impl("CVPR2025", "llm_agent", "anchor_gui_agent", lang="zh")
    # If we accidentally fed b1 back through the prefix logic, two Source lines
    # would appear. Simulate that by checking only one occurrence in real body.
    assert b1.count("> Source: ") == 1, b1[:200]


def test_venue_resource_lists_areas():
    body = read_venue_impl("CVPR2025", lang="zh")
    assert body.startswith("> Source: https://papernotes.org/CVPR2025/")
    assert "# CVPR2025" in body
    assert "llm_agent" in body or "image_generation" in body


def test_venue_resource_unknown_venue_returns_source_and_hint():
    body = read_venue_impl("ICCV2099", lang="zh")
    assert body.startswith("> Source: https://papernotes.org/ICCV2099/")
    assert "No notes found" in body


def test_note_resource_blocks_path_traversal():
    body = read_note_impl("..", "..", "pyproject", lang="zh")
    assert "Invalid note path" in body
    assert "[project]" not in body


def test_note_resource_allows_double_dot_in_slug_and_handles_bad_utf8(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPER_NOTES_MCP_DATA_DIR", str(tmp_path))
    area = tmp_path / "notes_zh/CVPR2025/llm_agent"
    area.mkdir(parents=True)
    (area / "v1..v2.md").write_text("# Valid\n", encoding="utf-8")
    (area / "bad_utf8.md").write_bytes(b"\xff")

    ok = read_note_impl("CVPR2025", "llm_agent", "v1..v2", lang="zh")
    assert "# Valid" in ok

    err = read_note_impl("CVPR2025", "llm_agent", "bad_utf8", lang="zh")
    assert "Cannot read local note" in err


def test_topic_resource_renders_curated_list_and_unknown_hint():
    body = read_topic_impl("llm_agent")
    assert body.startswith("> Source: https://papernotes.org/topics/llm_agent/")
    assert "Anchor: Vision-Language GUI Agent" in body
    assert "citations: 120" in body

    unknown = read_topic_impl("no_such_topic")
    assert unknown.startswith("> Source: https://papernotes.org/topics/no_such_topic/")
    assert "No curated topic found" in unknown

