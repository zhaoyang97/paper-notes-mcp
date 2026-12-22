"""Verify every L1 tool returns objects matching its declared TypedDict shape
and that the adaptive-SEO ``source_url`` field is always present and non-empty.

Each tool exposes a pure ``*_impl`` handler that the FastMCP-decorated tool
delegates to; tests call the ``*_impl`` directly to avoid depending on
FastMCP internals.
"""

from __future__ import annotations

from paper_notes_mcp.schemas import NoteDetailOutput
from paper_notes_mcp.services.note_sections import parse_sections, scan_sections
from paper_notes_mcp.tools.find_similar import find_similar_impl
from paper_notes_mcp.tools.get_note import get_note_impl
from paper_notes_mcp.tools.get_paper_meta import get_paper_meta_impl
from paper_notes_mcp.tools.get_topic_papers import get_topic_papers_impl
from paper_notes_mcp.tools.list_papers import list_papers_impl
from paper_notes_mcp.tools.search_notes import search_notes_impl

# ── search_notes ──


def test_search_notes_schema():
    out = search_notes_impl(query="gui agent", top_k=3)
    assert isinstance(out, list)
    assert out, "expected at least one hit for 'gui agent' in fixture corpus"
    for hit in out:
        for key in (
            "title", "arxiv_id", "venue", "area", "summary",
            "keywords", "score", "source_url", "confidence",
        ):
            assert key in hit, f"missing key: {key}"
        assert hit["source_url"].startswith("https://papernotes.org/"), hit["source_url"]
        assert hit["source_url"].endswith("/")


def test_search_notes_filters():
    out = search_notes_impl(query="gui agent", venue="CVPR2025", top_k=5)
    assert out
    for h in out:
        assert h["venue"] == "CVPR2025"


def test_search_notes_empty_query_returns_empty():
    assert search_notes_impl(query="   ", top_k=5) == []


def test_search_notes_top_k_capped():
    """Pathologically large top_k should be clamped to <=100 without error."""
    out = search_notes_impl(query="reasoning", top_k=10_000)
    assert len(out) <= 100


# ── get_note ──


def test_get_note_schema_known_arxiv():
    out = get_note_impl(id="2501.10001")
    assert out["arxiv_id"] == "2501.10001"
    assert out["venue"] == "CVPR2025"
    assert out["area"] == "llm_agent"
    assert out["source_url"].startswith("https://papernotes.org/")
    assert isinstance(out["sections"], dict)
    assert out["sections"], "expected section map to be populated from markdown body"
    assert "missing_sections" not in out
    assert "notice" not in out

    assert NoteDetailOutput(out).model_dump(mode="json") == out
    schema = NoteDetailOutput.model_json_schema()
    if schema.get("$ref") == "#/$defs/NoteDetailSchema":
        schema = schema["$defs"]["NoteDetailSchema"]
    assert "source_url" in schema["required"]
    assert schema["properties"]["missing_sections"]["items"]["type"] == "string"
    assert schema["properties"]["notice"]["type"] == "string"
    assert not {"missing_sections", "notice"}.intersection(schema["required"])


def test_get_note_by_filepath():
    out = get_note_impl(id="CVPR2025/llm_agent/anchor_gui_agent.md")
    assert out["arxiv_id"] == "2501.10001"


def test_get_note_unknown_returns_empty_shape():
    out = get_note_impl(id="9999.99999", sections=["method"])
    assert out["arxiv_id"] == "9999.99999"
    assert out["title"] == ""
    assert out["source_url"] == ""
    assert out["language_actual"] == ""
    assert "missing_sections" not in out
    assert "notice" not in out


def test_get_note_sections_filter_subsets_the_section_map():
    full = get_note_impl(id="2501.10001")
    assert len(full["sections"]) >= 2, "fixture note should have several sections"
    one = get_note_impl(id="2501.10001", sections=["一句话总结"])
    assert set(one["sections"]) <= set(full["sections"])
    assert len(one["sections"]) <= 1


def test_get_note_en_falls_back_to_zh_mirror():
    """No en index in fixtures, so requesting lang='en' must fall back to zh."""
    out = get_note_impl(id="2501.10001", lang="en")
    assert out["language_requested"] == "en"
    assert out["language_actual"] == "zh"
    assert out["title"]


def test_get_note_accepts_prefixed_and_versioned_arxiv_id():
    for variant in ("arXiv:2501.10001", "2501.10001v2", " 2501.10001 "):
        out = get_note_impl(id=variant)
        assert out["arxiv_id"] == "2501.10001"
        assert out["title"]


def test_get_note_sections_support_english_aliases_for_zh_headings():
    full = get_note_impl(id="2501.10001")
    one = get_note_impl(id="2501.10001", sections=["summary", "background"])
    assert one["sections"] == {
        heading: full["sections"][heading] for heading in ("一句话总结", "背景与动机")
    }
    assert "missing_sections" not in one
    assert "notice" not in one


def test_get_note_reports_only_unmatched_explicit_sections():
    full = get_note_impl(id="2501.10001")
    assert get_note_impl(id="2501.10001", sections=["  "]) == full

    partial = get_note_impl(id="2501.10001", sections=["method", "  ", "Appendix", "Resources"])
    assert partial["sections"] == {"方法详解": full["sections"]["方法详解"]}
    assert partial["missing_sections"] == ["Appendix", "Resources"]
    assert partial["notice"]
    assert partial["source_url"] == full["source_url"]
    assert NoteDetailOutput(partial).model_dump(mode="json") == partial


def test_get_note_does_not_fall_back_for_unavailable_sections(tmp_path, monkeypatch):
    import shutil

    from paper_notes_mcp.registry import resolve_data_dir

    data = tmp_path / "data"
    note_id = "CVPR2025/llm_agent/anchor_gui_agent.md"
    shutil.copytree(resolve_data_dir(), data)
    shutil.copyfile(data / "bm25_notes_zh.json", data / "bm25_notes_en.json")
    en_note = data / "notes_en" / note_id
    en_note.parent.mkdir(parents=True)
    en_note.write_text("## Summary\nEnglish summary.\n\n## Method\n\n", encoding="utf-8")
    monkeypatch.setenv("PAPER_NOTES_MCP_DATA_DIR", str(data))

    out = get_note_impl(note_id, sections=["method"], lang="en")
    assert not out["sections"]
    assert out["missing_sections"] == ["method"]
    assert out["notice"]
    assert out["language_actual"] == "en"
    assert out["source_url"].startswith("https://en.papernotes.org/")


def test_search_notes_en_falls_back_to_zh_when_en_index_absent():
    out = search_notes_impl(query="gui agent", top_k=3, lang="en")
    assert out
    assert out[0]["source_url"].startswith("https://papernotes.org/")


def test_find_similar_en_falls_back_to_zh_when_en_index_absent():
    out = find_similar_impl(id="arXiv:2501.10001v2", top_k=2, lang="en")
    assert out


# ── find_similar ──


def test_find_similar_schema():
    out = find_similar_impl(id="2501.10001", top_k=3)
    assert isinstance(out, list)
    assert out
    arxiv_ids = [h["arxiv_id"] for h in out]
    assert "2501.10001" not in arxiv_ids, "self should be excluded"
    for hit in out:
        assert hit["source_url"].startswith("https://papernotes.org/")


def test_find_similar_invalid_scope_silently_coerced():
    out = find_similar_impl(id="2501.10001", scope="totally_made_up", top_k=2)
    assert isinstance(out, list)


def test_find_similar_by_filepath_and_unknown_id():
    by_path = find_similar_impl(id="CVPR2025/llm_agent/anchor_gui_agent.md", top_k=2)
    assert isinstance(by_path, list)
    assert find_similar_impl(id="9999.99999", top_k=2) == []


def test_list_papers_filters_catalog():
    rows = list_papers_impl(venue="cvpr", area="llm_agent", acceptance_type="ORAL",
                            has_code=True, has_note=True)
    assert [row["arxiv_id"] for row in rows] == ["2501.10001"]
    assert [row["arxiv_id"] for row in list_papers_impl(has_note=False)] == ["2501.30000"]
    assert list_papers_impl(sort="title", top_k=1)[0]["arxiv_id"] == "2501.10001"


def test_catalog_only_paper_has_metadata_without_note():
    out = get_paper_meta_impl(arxiv_id="arXiv:2501.30000v2")
    assert out["title"] == "Catalog Only Paper"
    assert out["area"] == "image_generation"
    assert out["has_note_zh"] is False


# ── get_paper_meta ──


def test_get_paper_meta_known():
    out = get_paper_meta_impl(arxiv_id="2501.10001")
    assert out["arxiv_id"] == "2501.10001"
    assert out["code_url"] == "https://example.org/code"
    assert out["has_note_zh"] is True
    assert out["note_zh_url"].startswith("https://papernotes.org/CVPR2025/llm_agent/")
    assert out["has_note_en"] is False  # no en index in fixtures
    assert out["note_en_url"] == ""


def test_get_paper_meta_unknown_returns_empty_shape():
    out = get_paper_meta_impl(arxiv_id="9999.99999")
    assert out["arxiv_id"] == "9999.99999"
    assert out["has_note_zh"] is False
    assert out["title"] == ""


def test_registered_tools_have_read_only_annotations_and_meta_param_desc():
    from paper_notes_mcp.server import mcp

    tools = mcp._tool_manager.list_tools()
    assert len(tools) == 6
    for tool in tools:
        assert tool.annotations is not None
        assert tool.annotations.readOnlyHint is True
        assert tool.annotations.destructiveHint is False
        assert tool.annotations.idempotentHint is True
        assert tool.annotations.openWorldHint is False
    meta_tool = next(t for t in tools if t.name == "get_paper_meta")
    assert meta_tool.parameters["properties"]["arxiv_id"].get("description")


def test_sections_ignore_headings_inside_fences():
    code = "````python\n```\n## a code comment\nprint(1)\n````"
    body = (f"Preamble\n## Method ##\n{code}\n## Results\nScore 1.\n"
            "## Results\n## Results\nScore 2.")
    assert scan_sections(body) == [
        ("Method", code), ("Results", "Score 1."), ("Results", ""), ("Results", "Score 2.")
    ]
    assert list(parse_sections(body).items()) == [
        ("Method", code), ("Results", "Score 1.\n\nScore 2.")
    ]


def test_list_papers_distinguishes_local_and_published_notes(monkeypatch, tmp_path):
    import shutil

    from paper_notes_mcp.registry import resolve_data_dir

    shutil.copytree(resolve_data_dir(), tmp_path / "data")
    monkeypatch.setenv("PAPER_NOTES_MCP_DATA_DIR", str(tmp_path / "data"))
    catalog = tmp_path / "data/papers_with_notes.jsonl"
    original = catalog.read_text(encoding="utf-8")
    catalog.write_text(original.replace("https://papernotes.org/CVPR2025/llm_agent/anchor_gui_agent/", ""),
                       encoding="utf-8")
    rows = list_papers_impl(has_note=True, has_local_note=True, has_published_note=False)
    assert [p["local_note_zh_id"] for p in rows] == ["CVPR2025/llm_agent/anchor_gui_agent.md"]
    catalog.write_text(original, encoding="utf-8")
    (tmp_path / "data/notes_zh/CVPR2025/llm_agent/anchor_gui_agent.md").unlink()
    rows = list_papers_impl(has_local_note=False, has_published_note=True)
    assert len(rows) == 1
    assert rows[0]["note_zh_url"] and not rows[0]["local_note_zh_id"]


def test_get_note_falls_back_when_english_markdown_is_missing(tmp_path, monkeypatch):
    import shutil

    from paper_notes_mcp.registry import resolve_data_dir

    data = tmp_path / "data"
    shutil.copytree(resolve_data_dir(), data)
    shutil.copyfile(data / "bm25_notes_zh.json", data / "bm25_notes_en.json")
    monkeypatch.setenv("PAPER_NOTES_MCP_DATA_DIR", str(data))
    out = get_note_impl("CVPR2025/llm_agent/anchor_gui_agent.md", lang="en")
    assert out["language_requested"] == "en"
    assert out["language_actual"] == "zh"
    assert out["sections"]


def test_get_note_fallback_uses_same_venue_and_actual_path(tmp_path, monkeypatch):
    import json
    import shutil

    from paper_notes_mcp.registry import resolve_data_dir

    data = tmp_path / "data"
    shutil.copytree(resolve_data_dir(), data)
    zh_index = data / "bm25_notes_zh.json"
    shutil.copyfile(zh_index, data / "bm25_notes_en.json")
    original = "CVPR2025/llm_agent/anchor_gui_agent.md"
    translated = "CVPR2025/llm_agent/translated_gui_agent.md"
    other = "AAAI2026/llm_agent/other_gui_agent.md"
    mirror = data / "notes_zh"
    (mirror / other).parent.mkdir(parents=True)
    shutil.copyfile(mirror / original, mirror / other)
    (mirror / original).rename(mirror / translated)
    index = json.loads(zh_index.read_text(encoding="utf-8"))
    docs = index["documents"]
    doc = next(d for d in docs.values() if d["filepath"] == original)
    doc["filepath"] = other
    doc["venue"] = "AAAI2026"
    new_id = str(max(map(int, docs)) + 1)
    docs[new_id] = {**doc, "filepath": translated, "venue": "CVPR2025"}
    index["total_docs"] = len(docs)
    zh_index.write_text(json.dumps(index), encoding="utf-8")
    monkeypatch.setenv("PAPER_NOTES_MCP_DATA_DIR", str(data))

    out = get_note_impl(original, lang="en")
    assert out["language_actual"] == "zh"
    assert out["venue"] == "CVPR2025"
    assert out["source_url"].endswith("/CVPR2025/llm_agent/translated_gui_agent/")
    assert out["sections"]

    (mirror / translated).unlink()
    out = get_note_impl(original, lang="en")
    assert out["language_actual"] == "en"
    assert out["venue"] == "CVPR2025"
    assert not out["sections"]


def test_paper_meta_joins_catalog_by_note_venue(tmp_path, monkeypatch):
    import json
    import shutil

    from paper_notes_mcp.registry import resolve_data_dir

    data = tmp_path / "data"
    shutil.copytree(resolve_data_dir(), data)
    monkeypatch.setenv("PAPER_NOTES_MCP_DATA_DIR", str(data))
    catalog = data / "papers_with_notes.jsonl"
    matching = json.loads(catalog.read_text(encoding="utf-8").splitlines()[0])
    newer = {**matching, "venue": "CVPR2026", "year": 2026, "id": "new",
             "code_url": "https://example.org/other-venue"}
    catalog.write_text("\n".join(map(json.dumps, (newer, matching))), encoding="utf-8")
    meta = get_paper_meta_impl("2501.10001")
    assert meta["venue"] == "CVPR2025"
    assert meta["code_url"] == matching["code_url"]
    catalog.write_text(json.dumps(newer), encoding="utf-8")
    assert get_paper_meta_impl("2501.10001")["code_url"] == ""


def test_english_only_corpus_falls_back_from_default_zh(tmp_path, monkeypatch):
    import shutil

    import pytest

    from paper_notes_mcp.registry import resolve_data_dir
    from paper_notes_mcp.resources.note import read_note_impl
    from paper_notes_mcp.resources.venue import read_venue_impl

    src = resolve_data_dir()
    data = tmp_path / "en_only"
    data.mkdir()
    shutil.copyfile(src / "bm25_notes_zh.json", data / "bm25_notes_en.json")
    shutil.copytree(src / "notes_zh", data / "notes_en")
    monkeypatch.setenv("PAPER_NOTES_MCP_DATA_DIR", str(data))

    hits = search_notes_impl(query="gui agent", top_k=3)
    assert hits and hits[0]["language_actual"] == "en"
    assert hits[0]["source_url"].startswith("https://en.papernotes.org/")

    note = get_note_impl(id="2501.10001")
    assert note["language_requested"] == "zh"
    assert note["language_actual"] == "en"
    assert note["sections"]

    sims = find_similar_impl(id="2501.10001", top_k=2)
    assert sims and sims[0]["language_actual"] == "en"

    res_note = read_note_impl("CVPR2025", "llm_agent", "anchor_gui_agent")
    assert res_note.startswith("> Source: https://en.papernotes.org/")

    res_venue = read_venue_impl("CVPR2025")
    assert res_venue.startswith("> Source: https://en.papernotes.org/CVPR2025/")

    with pytest.raises(FileNotFoundError):
        search_notes_impl(query="gui agent", lang="classic")


def test_find_similar_weights_avoid_spurious_cjk_bigrams():
    from paper_notes_mcp.search.index import SearchIndex
    from paper_notes_mcp.search.result import SearchResult
    from paper_notes_mcp.services.note_service import NoteService

    service = NoteService.from_index(SearchIndex(), lang="zh")
    target = SearchResult(
        doc_id=0,
        score=0.0,
        title="图像生成",
        filepath="CVPR2025/image_generation/demo.md",
        venue="CVPR2025",
        area="image_generation",
        arxiv_id="2501.00001",
        summary="强化学习",
        keywords=["对比学习"],
    )
    weights = service._build_similarity_weights(target)
    assert weights["对比"] == 3.0
    assert weights["图像"] == 2.0
    assert weights["强化"] == 1.0
    for bad in ("对对", "比比", "学学", "习习", "习图", "成强"):
        assert bad not in weights


def test_get_topic_papers_overview_and_filters():
    overview = get_topic_papers_impl()
    assert overview["mode"] == "overview"
    assert overview["total_topics"] == 1
    assert overview["topics"][0]["key"] == "llm_agent"
    assert overview["topics"][0]["parent"] == "llm"
    assert overview["topics"][0]["total_notes"] == 120

    res = get_topic_papers_impl(topic="llm_agent", top_k=5)
    assert res["mode"] == "topic"
    assert res["source_url"] == "https://papernotes.org/topics/llm_agent/"
    assert len(res["papers"]) == 2
    assert res["papers"][0]["id"] == "CVPR2025/llm_agent/anchor_gui_agent.md"
    assert res["papers"][0]["citations"] == 120
    assert res["papers"][0]["distinction"] == "oral"

    awards = get_topic_papers_impl(topic="LLM Agent", distinction="award")
    assert [p["venue"] for p in awards["papers"]] == ["NeurIPS2025"]

    cvpr = get_topic_papers_impl(topic="llm_agent", venue="CVPR")
    assert [p["venue"] for p in cvpr["papers"]] == ["CVPR2025"]

    missing = get_topic_papers_impl(topic="nonexistent_topic")
    assert missing["mode"] == "not_found"
    assert "llm_agent" in missing["available_topics"]
