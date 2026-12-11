from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from paper_notes_mcp.registry import reset_cache
from paper_notes_mcp.services.facets import distinction_matches, extract_distinctions
from paper_notes_mcp.tools.get_note import get_note_impl
from paper_notes_mcp.tools.get_topic_papers import get_topic_papers_impl
from paper_notes_mcp.tools.list_papers import list_papers_impl
from paper_notes_mcp.tools.search_notes import search_notes_impl

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def test_extract_and_match_distinctions():
    md = (
        "---\n"
        "title: Sample\n"
        "distinctions:\n"
        "  - Best Student Paper\n"
        "  - Oral\n"
        "---\n"
        "# Sample\n"
    )
    labels = extract_distinctions(md)
    assert labels == ["Best Student Paper", "Oral"]
    assert distinction_matches(labels, "oral")
    assert distinction_matches(labels, "award")
    assert distinction_matches(labels, "best paper")
    assert distinction_matches(labels, "best student paper")
    assert not distinction_matches(labels, "spotlight")

    inline = "---\ndistinctions: [Highlight, Best Paper Honorable Mention]\n---\n# X\n"
    inline_labels = extract_distinctions(inline)
    assert inline_labels == ["Highlight", "Best Paper Honorable Mention"]
    assert distinction_matches(inline_labels, "highlight")
    assert distinction_matches(inline_labels, "award")
    assert distinction_matches(inline_labels, "best paper")


def test_end_to_end_distinctions_across_search_catalog_and_topics(tmp_path, monkeypatch):
    notes_dir = tmp_path / "paper_notes_private" / "docs"
    shutil.copytree(FIXTURES / "notes", notes_dir)
    anchor = notes_dir / "CVPR2025/llm_agent/anchor_gui_agent.md"
    anchor.write_text(
        "---\ndistinctions:\n  - Best Paper\n  - Oral\n---\n" + anchor.read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    out = tmp_path / "corpus"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "build_index.py"),
            "--lang",
            "zh",
            "--docs-root",
            str(tmp_path),
            "--catalog-dir",
            str(FIXTURES / "catalog"),
            "--topics-dir",
            str(FIXTURES / "topics"),
            "--out",
            str(out),
        ],
        check=True,
    )

    monkeypatch.setenv("PAPER_NOTES_MCP_DATA_DIR", str(out))
    reset_cache()

    # 1. search_notes supports distinction filter + empty query browse
    oral_hits = search_notes_impl(query="", venue="CVPR2025", distinction="oral", top_k=10)
    assert len(oral_hits) == 1
    assert oral_hits[0]["arxiv_id"] == "2501.10001"
    assert oral_hits[0]["distinctions"] == ["Best Paper", "Oral"]

    award_hits = search_notes_impl(query="gui agent", distinction="award", top_k=10)
    assert [h["arxiv_id"] for h in award_hits] == ["2501.10001"]

    # 2. get_note exposes distinctions
    detail = get_note_impl(id="2501.10001")
    assert detail["distinctions"] == ["Best Paper", "Oral"]

    # 3. list_papers merges note distinctions into acceptance_types and supports fuzzy award/oral matching
    listed_oral = list_papers_impl(venue="CVPR2025", acceptance_type="oral", top_k=10)
    assert [p["arxiv_id"] for p in listed_oral] == ["2501.10001"]
    assert "Oral" in listed_oral[0]["acceptance_types"]
    listed_award = list_papers_impl(venue="CVPR2025", acceptance_type="award", top_k=10)
    assert [p["arxiv_id"] for p in listed_award] == ["2501.10001"]

    # 4. get_topic_papers supports cross-topic queries when topic is omitted or "all"
    all_oral = get_topic_papers_impl(topic=None, distinction="oral", top_k=10)
    assert all_oral["mode"] == "topic"
    assert all_oral["key"] == "all"
    assert all_oral["papers"]
