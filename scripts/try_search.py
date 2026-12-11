#!/usr/bin/env python
"""Interactive search playground — type a query, see ranked notes instantly.

The fastest way to eyeball retrieval quality without wiring the server into a
real agent. Loads the BM25 index once, then runs a REPL.

Run::

    .venv/bin/python scripts/try_search.py                 # REPL
    .venv/bin/python scripts/try_search.py clip 后续        # one-shot

Inside the REPL:

    <any text>                 search_notes for that text
    v=CVPR2026 <text>          restrict to a venue
    k=8 <text>                 ask for top-8 (default 5)
    similar <arxiv|path>       find_similar from a seed note
    :q  /  quit  /  Ctrl-D     exit

Honors $PAPER_NOTES_MCP_DATA_DIR (else uses the bundled/built index).
"""

from __future__ import annotations

import sys

from paper_notes_mcp.tools.find_similar import find_similar_impl
from paper_notes_mcp.tools.search_notes import search_notes_impl


def _print_hits(hits: list[dict]) -> None:
    if not hits:
        print("  (no hits — try different / English keywords)")
        return
    for i, h in enumerate(hits, 1):
        title = h.get("title", "") or "(no title)"
        print(f"  {i}. [{h.get('area','?')}] {title[:72]}")
        meta = f"score={h.get('score', 0):.2f}"
        if h.get("arxiv_id"):
            meta += f"  arxiv={h['arxiv_id']}"
        kws = h.get("keywords") or []
        if kws:
            meta += f"  kw={kws[:4]}"
        print(f"     {meta}")
        if h.get("source_url"):
            print(f"     {h['source_url']}")


def _parse(line: str) -> tuple[str, dict]:
    """Return (mode, kwargs). mode is 'search' or 'similar'."""
    line = line.strip()
    if line.lower().startswith("similar "):
        return "similar", {"id": line[len("similar "):].strip()}

    venue: str | None = None
    top_k = 5
    tokens = []
    for tok in line.split():
        if tok.startswith("v=") and len(tok) > 2:
            venue = tok[2:]
        elif tok.startswith("k=") and tok[2:].isdigit():
            top_k = int(tok[2:])
        else:
            tokens.append(tok)
    return "search", {"query": " ".join(tokens), "venue": venue, "top_k": top_k}


def run_once(line: str) -> None:
    mode, kw = _parse(line)
    if mode == "similar":
        seed = kw["id"]
        print(f"\n find_similar({seed!r}) → top-5")
        _print_hits(find_similar_impl(id=seed, top_k=5))
        return
    if not kw["query"]:
        return
    label = kw["query"]
    extra = []
    if kw["venue"]:
        extra.append(f"venue={kw['venue']}")
    extra.append(f"top_k={kw['top_k']}")
    print(f"\n search_notes({label!r}) [{', '.join(extra)}]")
    _print_hits(search_notes_impl(**kw))


def main() -> int:
    # one-shot mode: everything after the script name is a single query
    if len(sys.argv) > 1:
        run_once(" ".join(sys.argv[1:]))
        return 0

    print("paper-notes-mcp · interactive search  (type :q to quit, 'help' for tips)")
    while True:
        try:
            line = input("\nquery> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if line in {":q", "quit", "exit"}:
            break
        if line == "help":
            print(__doc__)
            continue
        if not line:
            continue
        try:
            run_once(line)
        except Exception as exc:  # noqa: BLE001 — interactive tool, keep going
            print(f"  ! error: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
