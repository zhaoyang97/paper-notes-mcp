"""Ad-hoc manual probe of search_notes against the real CVPR2026 index.

Not part of the pytest suite — run directly:
    .venv/bin/python scripts/probe_search.py
"""

from paper_notes_mcp.tools.search_notes import search_notes_impl

QUERIES = [
    "CLIP",
    "CLIP 改进 微调",
    "vision language model 视觉语言模型",
    "即插即用 plug-and-play 模块",
    "即插即用",
    "plug and play module",
]

for q in QUERIES:
    print(f"\n===== search_notes: {q!r} (venue=CVPR2026, top_k=5) =====")
    hits = search_notes_impl(query=q, venue="CVPR2026", top_k=5)
    if not hits:
        print("  (no hits)")
    for i, h in enumerate(hits, 1):
        print(f"  {i}. [{h['area']}] {h['title'][:68]}")
        print(f"     score={h['score']:.2f}  arxiv={h['arxiv_id']}  kw={h['keywords'][:4]}")
