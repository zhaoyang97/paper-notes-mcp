"""Evaluation harness for ``find_similar`` v2.

We don't have hand-labeled ground truth at this scale, so the harness uses
four programmatic proxies that together give a defensible answer to "is the
new algorithm at least as good as the title-and-summary baseline?".

Metrics (all computed at ``top_k=10`` by default):

1. **area_coherence@10** — fraction of top-10 hits that share the anchor's
   subfield (area). Higher = better. Direct readout of the area boost.

2. **keyword_overlap@10** — mean Jaccard between the anchor's keyword set
   and each hit's keyword set, averaged across top-10. Higher = better.
   The new algorithm explicitly uses this as a re-rank signal so it should
   win this metric.

3. **diversity@10** — ``1 - mean pairwise Jaccard`` over the top-10 hits'
   ``title + keywords`` token bags. Higher = more diverse. MMR should help
   the new algorithm here vs. the baseline.

4. **proxy_recall@10** — proxy ground truth = top-15 corpus-wide candidates
   ranked by raw keyword Jaccard with the anchor (Jaccard ≥ 0.10, excluding
   self). Then ``|top10 ∩ proxy| / |proxy|``. Higher = better.

Run::

    python scripts/eval_find_similar.py --lang zh --n-anchors 50
    python scripts/eval_find_similar.py --lang zh --n-anchors 50 --out eval.md

The first form prints a markdown report to stdout. The second form writes it
to the given file. Case studies for 3 hand-picked anchors are appended at the
bottom so a human can sanity-check the numbers.

The title-and-summary unigram baseline builds
``query = title + " " + summary`` and returns BM25 top-k with no boosts and
no diversity step.
"""

from __future__ import annotations

import argparse
import os
import random
import sys
import time
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_ROOT = REPO_ROOT / "src"
sys.path.insert(0, str(SRC_ROOT))


# ─── CLI ───


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Evaluate find_similar v2 vs title-and-summary baseline.")
    p.add_argument("--lang", choices=["zh", "en", "classic"], default="zh")
    p.add_argument(
        "--index",
        type=Path,
        default=None,
        help="Override the runtime index (SQLite, gzip or JSON).",
    )
    p.add_argument(
        "--n-anchors",
        type=int,
        default=50,
        help="Number of anchor papers to sample (default: 50).",
    )
    p.add_argument(
        "--top-k",
        type=int,
        default=10,
        help="Top-k for the comparison (default: 10).",
    )
    p.add_argument(
        "--proxy-k",
        type=int,
        default=15,
        help="Size of the proxy ground-truth set per anchor (default: 15).",
    )
    p.add_argument(
        "--proxy-min-jaccard",
        type=float,
        default=0.10,
        help="Minimum keyword Jaccard to include in proxy ground truth (default: 0.10).",
    )
    p.add_argument(
        "--seed",
        type=int,
        default=20260528,
        help="Random seed for anchor sampling (default: 20260528).",
    )
    p.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Write the markdown report here. Default: stdout.",
    )
    p.add_argument(
        "--case-studies",
        default="2503.10437,2502.08813,2406.04321",
        help="Comma-separated arxiv ids to dump full top-5 comparisons for (default: 3 picked).",
    )
    return p.parse_args()


# ─── proxy ground truth + metrics ───


def keyword_set(kws) -> set[str]:
    return {kw.strip().lower() for kw in kws if kw.strip()}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    if inter == 0:
        return 0.0
    return inter / len(a | b)


def proxy_ground_truth(
    anchor_doc,
    all_docs: list,
    *,
    k: int,
    min_jaccard: float,
) -> list:
    """Top-k corpus-wide candidates by raw keyword Jaccard with anchor (excl. self)."""
    a_kws = keyword_set(anchor_doc.keywords)
    if not a_kws:
        return []
    scored = []
    for d in all_docs:
        if d.filepath == anchor_doc.filepath:
            continue
        if not d.keywords:
            continue
        j = jaccard(a_kws, keyword_set(d.keywords))
        if j >= min_jaccard:
            scored.append((j, d))
    scored.sort(key=lambda x: -x[0])
    return [d for _, d in scored[:k]]


def area_coherence_at_k(anchor_doc, hits) -> float:
    if not hits:
        return 0.0
    same = sum(1 for h in hits if h.area == anchor_doc.area)
    return same / len(hits)


def keyword_overlap_at_k(anchor_doc, hits) -> float:
    if not hits:
        return 0.0
    a_kws = keyword_set(anchor_doc.keywords)
    if not a_kws:
        return 0.0
    return sum(jaccard(a_kws, keyword_set(h.keywords)) for h in hits) / len(hits)


def diversity_at_k(hits) -> float:
    """1 - mean pairwise Jaccard over title+keyword token bags."""
    if len(hits) < 2:
        return 1.0
    bags = []
    for h in hits:
        bag = set()
        # cheap tokenization good enough for diversity measurement
        for tok in (h.title or "").lower().split():
            if len(tok) > 2:
                bag.add(tok)
        bag.update(keyword_set(h.keywords))
        bags.append(bag)
    sims = []
    for i in range(len(bags)):
        for j in range(i + 1, len(bags)):
            sims.append(jaccard(bags[i], bags[j]))
    return 1.0 - (sum(sims) / len(sims) if sims else 0.0)


def proxy_recall_at_k(hits, proxy) -> float:
    if not proxy:
        return float("nan")  # skip anchor in mean
    proxy_paths = {d.filepath for d in proxy}
    hit_paths = {h.filepath for h in hits}
    return len(hit_paths & proxy_paths) / len(proxy_paths)


# ─── anchor sampling ───


def sample_anchors(all_docs: list, n: int, seed: int) -> list:
    """Stratified sample: aim for breadth across areas + venues, keyword-rich anchors."""
    eligible = [d for d in all_docs if d.keywords and len(d.keywords) >= 4 and d.title]
    if not eligible:
        return []
    rng = random.Random(seed)
    by_area: dict[str, list] = defaultdict(list)
    for d in eligible:
        by_area[(d.venue, d.area)].append(d)
    # round-robin pick from each (venue, area) bucket
    buckets = list(by_area.values())
    rng.shuffle(buckets)
    for b in buckets:
        rng.shuffle(b)
    chosen, cursors = [], [0] * len(buckets)
    while len(chosen) < n:
        added_this_round = False
        for i, b in enumerate(buckets):
            if cursors[i] < len(b):
                chosen.append(b[cursors[i]])
                cursors[i] += 1
                added_this_round = True
                if len(chosen) >= n:
                    break
        if not added_this_round:
            break
    return chosen[:n]


# ─── algorithms under test ───


def baseline_top_k(index, anchor_doc, k: int, *, idf=None):
    """Rank title and summary unigrams without boosts or diversification."""
    from paper_notes_mcp.search.tokenizer import tokenize_unigrams
    from paper_notes_mcp.services.note_service import BM25_B, BM25_K1

    get_idf = index.get_idf if idf is None else idf
    scores: dict[int, float] = defaultdict(float)
    for term in tokenize_unigrams(f"{anchor_doc.title} {anchor_doc.summary}"):
        weight = get_idf(term)
        for doc_id, frequency in index.get_postings(term):
            document = index.documents[doc_id]
            length_scale = 1 - BM25_B + BM25_B * document.doc_length / index.avg_doc_length
            tf = frequency * (BM25_K1 + 1) / (frequency + BM25_K1 * length_scale)
            if document.filepath != anchor_doc.filepath:
                scores[doc_id] += weight * tf
    ranked = sorted(scores, key=scores.__getitem__, reverse=True)
    return [index.documents[doc_id] for doc_id in ranked[:k]]


def new_top_k(service, anchor_doc, k: int, *, diversify: bool):
    hits = service.find_similar(anchor_doc.filepath, top_k=k, scope="all", diversify=diversify)
    # NoteHit doesn't carry doc_id; align with baseline's filepath-keyed structure
    return hits


# ─── report ───


def fmt_pct(x: float) -> str:
    if x != x:  # NaN
        return "  n/a"
    return f"{x * 100:5.1f}%"


def mean(xs):
    xs = [x for x in xs if x == x]  # drop NaN
    return sum(xs) / len(xs) if xs else float("nan")


def main() -> None:
    args = parse_args()
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")

    from paper_notes_mcp.registry import index_path as resolve_index
    from paper_notes_mcp.services.note_service import NoteService

    index_path = args.index or resolve_index(args.lang)
    if not index_path.is_file():
        sys.exit(f"Index not found at {index_path}. Build it first for {args.lang}.")

    print("# find_similar v2 — Evaluation report", file=sys.stderr)
    print(f"\nLoading {index_path.name}…", file=sys.stderr)
    t0 = time.time()
    service = NoteService.load(index_path, lang=args.lang)
    idx = service.index

    cached_idf = lru_cache(maxsize=4096)(idx.get_idf)

    all_docs = list(idx.documents.values())
    print(f"  loaded {len(all_docs)} docs in {time.time() - t0:.1f}s", file=sys.stderr)

    # ── anchor sampling ──
    anchors = sample_anchors(all_docs, n=args.n_anchors, seed=args.seed)
    print(f"  sampled {len(anchors)} keyword-rich anchors", file=sys.stderr)

    # ── per-anchor metrics ──
    rows = {
        "baseline":      defaultdict(list),
        "new_no_mmr":    defaultdict(list),
        "new_with_mmr":  defaultdict(list),
    }

    proxy_sizes = []
    n_anchors_with_proxy = 0

    t_eval = time.time()
    for i, anchor in enumerate(anchors, 1):
        if i % 10 == 0:
            print(f"  evaluating anchor {i}/{len(anchors)} …", file=sys.stderr)
        proxy = proxy_ground_truth(
            anchor, all_docs, k=args.proxy_k, min_jaccard=args.proxy_min_jaccard
        )
        proxy_sizes.append(len(proxy))
        if proxy:
            n_anchors_with_proxy += 1

        for label, hits in (
            ("baseline",     baseline_top_k(idx, anchor, args.top_k, idf=cached_idf)),
            ("new_no_mmr",   new_top_k(service, anchor, args.top_k, diversify=False)),
            ("new_with_mmr", new_top_k(service, anchor, args.top_k, diversify=True)),
        ):
            rows[label]["area@10"].append(area_coherence_at_k(anchor, hits))
            rows[label]["kw@10"].append(keyword_overlap_at_k(anchor, hits))
            rows[label]["div@10"].append(diversity_at_k(hits))
            rows[label]["recall@10"].append(proxy_recall_at_k(hits, proxy))

    print(f"  done in {time.time() - t_eval:.1f}s", file=sys.stderr)

    # ── render markdown report ──
    out_lines: list[str] = []
    out_lines.append("# `find_similar` v2 — evaluation vs title-and-summary baseline\n")
    out_lines.append(f"- corpus: `{index_path.name}` ({len(all_docs)} docs)")
    out_lines.append(f"- anchors sampled: {len(anchors)} (stratified across (venue, area), seed={args.seed})")
    out_lines.append(
        f"- proxy ground truth: top-{args.proxy_k} corpus-wide by keyword Jaccard "
        f"(min Jaccard {args.proxy_min_jaccard}); {n_anchors_with_proxy}/{len(anchors)} anchors have a non-empty proxy "
        f"(mean size {sum(proxy_sizes) / len(proxy_sizes):.1f})"
    )
    out_lines.append("")
    out_lines.append("## Aggregate metrics (mean over anchors, higher is better)\n")
    out_lines.append(
        "| Algorithm          | area@10 | kw@10   | div@10  | recall@10 |"
    )
    out_lines.append(
        "|--------------------|---------|---------|---------|-----------|"
    )
    for label in ("baseline", "new_no_mmr", "new_with_mmr"):
        out_lines.append(
            f"| `{label:<18}` "
            f"| {fmt_pct(mean(rows[label]['area@10']))} "
            f"| {fmt_pct(mean(rows[label]['kw@10']))} "
            f"| {fmt_pct(mean(rows[label]['div@10']))} "
            f"| {fmt_pct(mean(rows[label]['recall@10']))} |"
        )
    out_lines.append("")
    out_lines.append("## Deltas vs baseline\n")
    out_lines.append(
        "| Algorithm          | Δarea | Δkw   | Δdiv  | Δrecall |"
    )
    out_lines.append(
        "|--------------------|-------|-------|-------|---------|"
    )
    for label in ("new_no_mmr", "new_with_mmr"):
        out_lines.append(
            f"| `{label:<18}` "
            f"| {(mean(rows[label]['area@10']) - mean(rows['baseline']['area@10'])) * 100:+5.1f}pp "
            f"| {(mean(rows[label]['kw@10']) - mean(rows['baseline']['kw@10'])) * 100:+5.1f}pp "
            f"| {(mean(rows[label]['div@10']) - mean(rows['baseline']['div@10'])) * 100:+5.1f}pp "
            f"| {(mean(rows[label]['recall@10']) - mean(rows['baseline']['recall@10'])) * 100:+5.1f}pp |"
        )
    out_lines.append("")
    out_lines.append(
        "> `pp` = percentage points. Target: `Δrecall ≥ +15pp` "
        "for `new_with_mmr` vs `baseline`."
    )
    out_lines.append("")

    # ── case studies ──
    out_lines.append("## Case studies\n")
    case_ids = [s.strip() for s in args.case_studies.split(",") if s.strip()]
    by_arxiv = {d.arxiv_id: d for d in all_docs if d.arxiv_id}
    for arxiv_id in case_ids:
        anchor = by_arxiv.get(arxiv_id)
        if anchor is None:
            out_lines.append(f"### `{arxiv_id}` — not found in corpus\n")
            continue
        out_lines.append(
            f"### Anchor `{arxiv_id}` — {anchor.venue} / {anchor.area}\n"
        )
        out_lines.append(f"> **{anchor.title}**\n")
        out_lines.append(f"> keywords: {', '.join(anchor.keywords[:6])}\n")
        out_lines.append("")
        out_lines.append("| # | baseline (title — venue/area) | new_with_mmr (title — venue/area) |")
        out_lines.append("|---|-------------------------------|-----------------------------------|")
        b = baseline_top_k(idx, anchor, 5, idf=cached_idf)
        n = new_top_k(service, anchor, 5, diversify=True)
        for i in range(5):
            bi = f"{b[i].title[:60]} — {b[i].venue}/{b[i].area}" if i < len(b) else "—"
            ni = f"{n[i].title[:60]} — {n[i].venue}/{n[i].area}" if i < len(n) else "—"
            out_lines.append(f"| {i + 1} | {bi} | {ni} |")
        out_lines.append("")

    report = "\n".join(out_lines)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(report, encoding="utf-8")
        print(f"\nReport written to {args.out}", file=sys.stderr)
    else:
        print(report)


if __name__ == "__main__":
    main()
