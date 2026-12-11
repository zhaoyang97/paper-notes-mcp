# paper-notes-mcp

[中文](README.md) | **English**

[![CI](https://github.com/zhaoyang97/paper-notes-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/zhaoyang97/paper-notes-mcp/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/Code%20License-MIT-blue.svg)](LICENSE)
[![Data: CC BY-NC-SA 4.0](https://img.shields.io/badge/Data%20License-CC%20BY--NC--SA%204.0-lightgrey.svg)](LICENSE-DATA)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)
[![GitHub issues](https://img.shields.io/github/issues/zhaoyang97/paper-notes-mcp)](https://github.com/zhaoyang97/paper-notes-mcp/issues)

The code is MIT licensed; Paper Notes data is licensed CC BY-NC-SA 4.0.
See [LICENSE](LICENSE) and [LICENSE-DATA](LICENSE-DATA).

A local stdio MCP server for searching AI conference notes, reading their
sections, finding related papers, and browsing an optional conference catalog.

Backed by the [Paper-Notes](https://papernotes.org) corpus (CC BY-NC-SA 4.0).

- Browse Top 100 online by topic: [All Topics](https://en.papernotes.org/topics/) · [LLM](https://en.papernotes.org/topics/llm/) · [Multimodal VLM](https://en.papernotes.org/topics/multimodal_vlm/) · [Visual Perception](https://en.papernotes.org/topics/vision_perception/) · [Autonomous Driving](https://en.papernotes.org/topics/autonomous_driving/) · [Awesome Classic Deep Notes](https://awesome.papernotes.org/en/)

---

## Why

Today, a generalist agent asked "what should I read on GUI agents from CVPR 2026?"
will smash the arXiv search API and return 100+ irrelevant hits.

This server exposes a corpus where humans + LLMs have already done the reading,
written ~1 page of structured notes per paper (summary / method / experiments /
limitations / related), and bucketed each paper into a 46-class taxonomy across
11 top AI venues (CVPR / ICCV / NeurIPS / ICML / ICLR / ACL / AAAI / ECCV / …).

The agent calls `search_notes("GUI agent")` and gets back a ranked list of
hand-curated entries, each with a `source_url` pointing to the canonical web
page so the agent can cite it.

## Install

Let your agent install it automatically by asking it to follow
[docs/install-with-agent_en.md](docs/install-with-agent_en.md), or see
[docs/manual-install_en.md](docs/manual-install_en.md) for manual setup and host
configuration snippets (Claude Code, Codex CLI, VS Code / Copilot, Claude
Desktop, Cursor, Cline, Continue, Gemini CLI, Windsurf). No network calls are
made by the server at runtime.

### Example workflow

```text
User: Find 3 CVPR 2025 GUI agent papers, summarize the first paper's method,
      and suggest related work.

Agent:
  1. search_notes(query="GUI agent", venue="CVPR2025", top_k=3)
     -> ranked hits with id, venue, keywords, summary, and source_url
  2. get_note(id="CVPR2025/llm_agent/...", sections=["summary", "method"])
     -> structured sections plus the canonical papernotes.org citation URL
  3. find_similar(id="CVPR2025/llm_agent/...", top_k=5)
     -> related papers ranked by BM25 + keyword Jaccard + area boost + MMR
```

## What's exposed

### Tools

| Tool              | Purpose                                                                  |
|-------------------|--------------------------------------------------------------------------|
| `search_notes`    | BM25 keyword search (CJK-bigram tokenizer; venue/series, year, keyword filters, top-k) |
| `get_note`        | Fetch one note as structured sections                                    |
| `find_similar`    | Improved similarity (keyword + area boost + MMR diversity) — see below   |
| `list_papers`     | Browse the optional catalog by venue, topic, acceptance type, code and note availability          |
| `get_paper_meta`  | arXiv ID → venue, note URLs and code URL                  |
| `get_topic_papers`| Browse curated cross-conference Top-100 reading lists per research topic |

Pass a search or similarity hit’s `id` and `language_actual` as `id` and
`lang` to `get_note`, including when the paper has no arXiv ID.

Every hit carries `venue` (e.g. `CVPR2025`), `venue_series` (e.g. `CVPR`),
`year` (e.g. `2025`) and the human-curated `keywords`, so an agent can filter
and cite straight from the result.

In the paper catalog, use `has_local_note` for locally readable notes or
`has_published_note` for website links. `has_note` matches either. Local note
IDs are returned separately for Chinese and English.

### Search facets (`search_notes`)

Besides `query`, `search_notes` accepts these optional filters (applied as a
post-filter, preserving BM25 rank order):

| Param | Meaning |
|-------|---------|
| `venue` | a full venue (`CVPR2025`) **or** a series only (`CVPR` spans all years); case/punctuation-insensitive |
| `area` | subfield slug (e.g. `multimodal_vlm`), case-insensitive |
| `year` / `year_min` / `year_max` | exact or range filter on the year parsed from the venue |
| `keywords_any` / `keywords_all` | case-insensitive substring match on the keyword tags (any / all) |

Chinese text additionally gets **CJK bigrams** (adjacent-character pairs, on
title/summary/keywords only) to mitigate poor recall of Chinese concept terms
under a single-character BM25 model.

### Resources

```
papernotes://note/{venue}/{area}/{slug}
papernotes://topic/{topic}
papernotes://venue/{venue}
```

Every resource read auto-prepends `> Source: <canonical_url>` to the markdown
body, so any LLM that surfaces the content naturally carries the citation.

### Improved `find_similar`

Built-in `SearchEngine.similar_notes` in the upstream `paper_notes` package
uses only `title + summary` as a pseudo-query and ignores keywords / area /
diversity. We replace it with a four-step pipeline:

1. **Weighted query**: deduplicated bag with `keywords ×3 + title ×2 + summary ×1`,
   stopwords stripped, capped to ~60 unique tokens.
2. **BM25 + keyword Jaccard**: BM25 top-200 → add `α · jaccard(keywords)` so
   curated keyword overlap can promote ~1 rank.
3. **Area / venue boost**: same-area `×1.30`, same-venue `×1.10` (configurable).
4. **MMR diversification**: λ=0.7 over title+keyword token sets to avoid
   near-duplicate clumps in the final top-k.

See [`src/paper_notes_mcp/services/note_service.py`](src/paper_notes_mcp/services/note_service.py)
for the implementation and tunables. The first end-to-end evaluation on the
full Chinese corpus (50 anchors stratified by venue × area) shows
**Δarea +22.2pp, Δkeyword +2.0pp, Δproxy-recall +7.5pp vs the upstream
baseline** with no diversity regression.

## Development

```bash
git clone https://github.com/zhaoyang97/paper-notes-mcp
cd paper-notes-mcp
pip install -e ".[dev]"

# Build a local corpus from any Paper-Notes docs checkout
python scripts/build_index.py --lang zh --zh-docs /path/to/Paper-Notes/docs --venues CVPR2025 --out .local-corpus

# Run the server (stdio)
python -m paper_notes_mcp

# Tests
pytest -q
```

## License

This project is **dual-licensed** — you must honor both:

- **Code** (`src/paper_notes_mcp/` excluding `data/`, plus `scripts/`,
  `tests/`): **MIT** — see [`LICENSE`](LICENSE). Commercial use OK.
- **Corpus data** (prebuilt GitHub Releases archives or locally built
  `notes_zh/**`, `notes_en/**`, `bm25_notes_*.sqlite3/.json.gz/.json`,
  `papers_with_notes.jsonl`, `topics.json`): **CC BY-NC-SA 4.0** (Attribution
  — NonCommercial — ShareAlike), sourced from <https://papernotes.org>. See
  [`LICENSE-DATA`](LICENSE-DATA) and the co-located
  [`src/paper_notes_mcp/data/LICENSE.txt`](src/paper_notes_mcp/data/LICENSE.txt).
  **No commercial use**; please preserve the `source_url` field included
  with every response when redistributing.
## Related

- [Paper-Notes](https://github.com/zhaoyang97/Paper-Notes) — the upstream
  paper-note corpus (CC BY-NC-SA 4.0)
- [Awesome-Papers](https://github.com/zhaoyang97/Awesome-Papers) — 134 classic
  AI paper deep-dives (Phase 1 integration)
- [papers-with-notes](https://github.com/zhaoyang97/papers-with-notes) — the
  flat paper-index lists

## Contributing

Issues and pull requests are welcome:

- Report bugs, search quality issues, or feature requests in [GitHub Issues](https://github.com/zhaoyang97/paper-notes-mcp/issues).
- Submit PRs for new tools, ranking improvements, tests, or documentation — see [CONTRIBUTING.md](CONTRIBUTING.md) for local setup and guidelines.
