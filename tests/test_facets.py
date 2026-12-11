"""Tests for the facet filters (venue series / year / keyword) and the
CJK-bigram tokenizer used by the BM25 index.

Integration tests run through ``search_notes_impl`` against the tiny fixture
corpus built by ``conftest.py`` (CVPR2025 + NeurIPS2025, all year 2025).
"""

from __future__ import annotations

import pytest

from paper_notes_mcp.search.index import SearchIndex
from paper_notes_mcp.search.tokenizer import (
    cjk_bigrams,
    expand_bilingual_query,
    tokenize_cjk,
)
from paper_notes_mcp.services.facets import (
    keywords_match,
    split_venue,
    venue_matches,
    year_matches,
)
from paper_notes_mcp.tools.get_paper_meta import (
    get_paper_meta_impl,
    normalize_arxiv_id,
)
from paper_notes_mcp.tools.search_notes import search_notes_impl

# ── split_venue ──


@pytest.mark.parametrize(
    "venue,expected",
    [
        ("CVPR2025", ("CVPR", 2025)),
        ("NeurIPS2025", ("NeurIPS", 2025)),
        ("arxiv2026", ("arxiv", 2026)),
        ("ECCV2024", ("ECCV", 2024)),
        ("weirdvenue", ("weirdvenue", None)),
        ("", ("", None)),
    ],
)
def test_split_venue(venue, expected):
    assert split_venue(venue) == expected


# ── venue_matches ──


def test_venue_matches_series_only():
    assert venue_matches("CVPR2025", "CVPR")
    assert venue_matches("CVPR2026", "CVPR")
    assert not venue_matches("ICCV2025", "CVPR")


def test_venue_matches_is_case_and_punct_insensitive():
    assert venue_matches("CVPR2025", "cvpr")
    assert venue_matches("CVPR2025", "CVPR2025")
    assert venue_matches("CVPR2025", "cvpr 2025")
    assert venue_matches("CVPR2025", "cvpr-2025")


def test_venue_matches_none_is_passthrough():
    assert venue_matches("CVPR2025", None)
    assert venue_matches("CVPR2025", "")


# ── year_matches ──


def test_year_matches_exact_and_ranges():
    assert year_matches(2025, year=2025)
    assert not year_matches(2025, year=2024)
    assert year_matches(2025, year_min=2024)
    assert not year_matches(2025, year_min=2026)
    assert year_matches(2025, year_max=2025)
    assert not year_matches(2025, year_max=2024)


def test_year_matches_no_constraint_passes_even_unknown():
    assert year_matches(None)
    assert year_matches(2025)


def test_year_matches_unknown_year_excluded_when_constrained():
    assert not year_matches(None, year=2025)
    assert not year_matches(None, year_min=2024)


# ── keywords_match ──


def test_keywords_match_any_all_substring():
    tags = ["click prediction", "gui agent", "screenshot"]
    assert keywords_match(tags, keywords_any=["click"])
    assert keywords_match(tags, keywords_all=["click", "gui"])
    assert not keywords_match(tags, keywords_all=["click", "nonexistent"])
    assert not keywords_match(tags, keywords_any=["nonexistent"])


def test_keywords_match_empty_filters_passthrough():
    assert keywords_match(["anything"])
    assert keywords_match([], keywords_any=None, keywords_all=None)


# ── CJK bigram tokenizer ──


def test_cjk_bigrams_adjacent_only():
    # 即/插/即/用 are four adjacent CJK chars → three bigrams.
    assert cjk_bigrams(["即", "插", "即", "用"]) == ["即插", "插即", "即用"]
    # English tokens break adjacency.
    assert cjk_bigrams(["即", "plug", "用"]) == []


def test_tokenize_cjk_emits_unigrams_and_bigrams():
    toks = tokenize_cjk("即插即用")
    assert {"即", "插", "用"} <= set(toks)  # unigrams
    assert {"即插", "插即", "即用"} <= set(toks)  # bigrams


def test_tokenize_cjk_mixed_script():
    toks = tokenize_cjk("Plug即插")
    assert "plug" in toks
    assert "即插" in toks


def test_tokenize_cjk_english_only_has_no_bigrams():
    toks = tokenize_cjk("hello world")
    assert toks == ["hello", "world"]


def test_cjksearchindex_tokenize_matches_helper():
    assert SearchIndex.tokenize("即插即用") == tokenize_cjk("即插即用")


def test_expand_bilingual_query_adds_missing_counterpart():
    assert "plug and play" in expand_bilingual_query("CVPR2026 即插即用 模块")
    assert "即插即用" in expand_bilingual_query("plug-and-play module")
    # Already bilingual -> do not duplicate
    mixed = "即插即用 plug and play"
    assert expand_bilingual_query(mixed) == mixed


def test_cjk_index_gzip_roundtrip(tmp_path):
    from paper_notes_mcp.registry import get_note_service

    src_idx = get_note_service("zh").index
    gz_path = tmp_path / "bm25_notes_zh.json.gz"
    src_idx.save(gz_path)
    assert gz_path.exists() and gz_path.stat().st_size > 0

    loaded = SearchIndex()
    n = loaded.load(gz_path)
    assert n == src_idx.total_docs
    assert loaded.doc_freq == src_idx.doc_freq


# ── integration: venue facet ──


def test_search_venue_series_filter():
    out = search_notes_impl(query="gui agent", venue="CVPR", top_k=10)
    assert out
    for h in out:
        assert h["venue"] == "CVPR2025"
        assert h["venue_series"] == "CVPR"
        assert h["year"] == 2025


def test_search_venue_series_case_insensitive():
    out = search_notes_impl(query="gui agent", venue="cvpr", top_k=10)
    assert out
    assert all(h["venue_series"] == "CVPR" for h in out)


def test_search_venue_full_still_works():
    out = search_notes_impl(query="gui agent click", venue="CVPR2025", top_k=10)
    assert out
    assert all(h["venue"] == "CVPR2025" for h in out)


def test_search_other_series_isolated():
    out = search_notes_impl(query="reasoning", venue="NeurIPS", top_k=10)
    assert out
    for h in out:
        assert h["venue"] == "NeurIPS2025"
        assert h["venue_series"] == "NeurIPS"


# ── integration: year facet ──


def test_search_year_exact():
    assert search_notes_impl(query="gui agent", year=2025, top_k=10)
    assert search_notes_impl(query="gui agent", year=2024, top_k=10) == []


def test_search_year_range():
    assert search_notes_impl(query="gui agent", year_min=2026, top_k=10) == []
    assert search_notes_impl(query="gui agent", year_max=2025, top_k=10)


# ── integration: keyword facet ──


def test_search_keywords_all():
    out = search_notes_impl(
        query="gui agent click prediction", keywords_all=["click"], top_k=10
    )
    assert out
    assert any(h["arxiv_id"] == "2501.10001" for h in out)


def test_search_keywords_any_no_match_returns_empty():
    out = search_notes_impl(
        query="gui agent", keywords_any=["totally_absent_tag"], top_k=10
    )
    assert out == []


# ── integration: schema carries new fields ──


def test_search_hits_carry_year_and_series():
    out = search_notes_impl(query="gui agent", top_k=3)
    assert out
    for h in out:
        assert "year" in h and "venue_series" in h


def test_get_paper_meta_carries_year_and_series():
    out = get_paper_meta_impl(arxiv_id="2501.10001")
    assert out["venue_series"] == "CVPR"
    assert out["year"] == 2025


# ── arxiv_id normalization (get_paper_meta) ──


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("2501.10001", "2501.10001"),
        ("  2501.10001  ", "2501.10001"),
        ("arXiv:2501.10001", "2501.10001"),
        ("arxiv:2501.10001", "2501.10001"),
        ("2501.10001v2", "2501.10001"),
        ("arXiv:2501.10001v3", "2501.10001"),
        ("ARXIV: 2501.10001V1", "2501.10001"),
    ],
)
def test_normalize_arxiv_id(raw, expected):
    assert normalize_arxiv_id(raw) == expected


def test_get_paper_meta_accepts_prefixed_and_versioned_id():
    base = get_paper_meta_impl(arxiv_id="2501.10001")
    for variant in ("arXiv:2501.10001", "2501.10001v2", " 2501.10001 "):
        out = get_paper_meta_impl(arxiv_id=variant)
        assert out["venue"] == base["venue"]
        assert out["has_note_zh"] == base["has_note_zh"]
        # The returned id is normalised to the bare form.
        assert out["arxiv_id"] == "2501.10001"


# ── empty facets behave like no facets ──


def test_empty_facets_equivalent_to_no_facets():
    plain = search_notes_impl(query="gui agent", top_k=10)
    empty = search_notes_impl(
        query="gui agent",
        venue="",
        area="",
        keywords_any=[],
        keywords_all=[],
        top_k=10,
    )
    assert [h["arxiv_id"] for h in empty] == [h["arxiv_id"] for h in plain]

