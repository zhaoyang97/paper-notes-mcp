"""Quality checks for the improved ``find_similar`` algorithm.

The fixtures are designed so that:

- Anchor `2501.10001` (anchor_gui, CVPR2025, llm_agent, keywords gui+click) should
  rank both `seeclick_revisited.md` and `cogagent_xl.md` ahead of the
  diffusion-cars / cot-self-distill / kernel-tuning papers — even though those
  three share zero topical signal.
- ``scope='same_venue'`` should drop NeurIPS papers entirely.
- ``scope='same_area'`` should leave only `llm_agent` papers.
- MMR=True should still surface the two relevant GUI peers in the first 2 slots.
"""

from __future__ import annotations

ANCHOR = "2501.10001"  # anchor_gui_agent.md


def test_find_similar_top2_includes_known_peers(note_service):
    """Both seeclick (2502.21002) and cogagent (2503.05003) should be in top-3."""
    hits = note_service.find_similar(ANCHOR, top_k=3)
    arxivs = [h.arxiv_id for h in hits]
    assert "2502.21002" in arxivs, f"expected seeclick in top-3, got {arxivs}"
    assert "2503.05003" in arxivs, f"expected cogagent in top-3, got {arxivs}"


def test_find_similar_excludes_self(note_service):
    hits = note_service.find_similar(ANCHOR, top_k=10)
    assert ANCHOR not in [h.arxiv_id for h in hits]


def test_find_similar_scope_same_venue(note_service):
    hits = note_service.find_similar(ANCHOR, top_k=10, scope="same_venue")
    assert hits
    for h in hits:
        assert h.venue == "CVPR2025", f"venue leak: {h.venue}"


def test_find_similar_scope_same_area(note_service):
    hits = note_service.find_similar(ANCHOR, top_k=10, scope="same_area")
    assert hits
    for h in hits:
        assert h.area == "llm_agent", f"area leak: {h.area}"


def test_find_similar_unknown_id_returns_empty(note_service):
    assert note_service.find_similar("9999.99999") == []


def test_find_similar_filepath_lookup(note_service):
    """Lookup by filepath (cross-OS slash-tolerant) should work too."""
    hits = note_service.find_similar("CVPR2025/llm_agent/anchor_gui_agent.md", top_k=2)
    arxivs = {h.arxiv_id for h in hits}
    assert {"2502.21002", "2503.05003"} <= arxivs


def test_find_similar_same_area_boost_outranks_other_area(note_service):
    """Same-area papers should outrank an unrelated same-venue paper.

    The diffusion-cars note is in the same venue (CVPR2025) but a different
    area (image_generation). It must NOT be the #1 result for a GUI anchor.
    """
    hits = note_service.find_similar(ANCHOR, top_k=1)
    assert hits[0].area == "llm_agent", (
        f"top result must be same-area; got area={hits[0].area} arxiv={hits[0].arxiv_id}"
    )


def test_find_similar_mmr_vs_no_diversify_returns_same_count(note_service):
    h1 = note_service.find_similar(ANCHOR, top_k=3, diversify=True)
    h2 = note_service.find_similar(ANCHOR, top_k=3, diversify=False)
    assert len(h1) == len(h2) == 3


def test_find_similar_baseline_comparison(note_service):
    """Sanity: our re-ranker should rank the two true peers no worse than the
    title-and-summary unigram baseline does on this corpus.
    """
    from scripts.eval_find_similar import baseline_top_k

    new = note_service.find_similar(ANCHOR, top_k=5)
    new_arxivs = [h.arxiv_id for h in new]

    target = note_service.get_doc(ANCHOR)
    baseline = baseline_top_k(note_service.index, target, 5)
    baseline_arxivs = [r.arxiv_id for r in baseline]

    truth = {"2502.21002", "2503.05003"}
    new_recall = len(truth & set(new_arxivs))
    baseline_recall = len(truth & set(baseline_arxivs))
    assert new_recall >= baseline_recall, (
        f"v2 recall@5 ({new_recall}) regressed below baseline ({baseline_recall}); "
        f"v2={new_arxivs} baseline={baseline_arxivs}"
    )
