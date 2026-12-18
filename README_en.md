# paper-notes-mcp

[中文](README.md) | **English**

[![CI](https://github.com/zhaoyang97/paper-notes-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/zhaoyang97/paper-notes-mcp/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/Code%20License-MIT-blue.svg)](https://github.com/zhaoyang97/paper-notes-mcp/blob/main/LICENSE)
[![Data: CC BY-NC-SA 4.0](https://img.shields.io/badge/Data%20License-CC%20BY--NC--SA%204.0-lightgrey.svg)](https://github.com/zhaoyang97/paper-notes-mcp/blob/main/LICENSE-DATA)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/zhaoyang97/paper-notes-mcp/blob/main/CONTRIBUTING.md)
[![GitHub issues](https://img.shields.io/github/issues/zhaoyang97/paper-notes-mcp)](https://github.com/zhaoyang97/paper-notes-mcp/issues)

> Connect curated AI conference paper notes and conference catalogs to your coding or research agent — local stdio, zero runtime network calls, canonical citation URLs included.

`paper-notes-mcp` is a local stdio **Model Context Protocol (MCP) server** that connects the structured [Paper Notes](https://en.papernotes.org/) corpus (CC BY-NC-SA 4.0) to GitHub Copilot, Claude Code, Codex CLI, Cursor, Claude Desktop, Cline, Continue, Gemini CLI, Windsurf, and other MCP hosts.

- **Read online**: [Paper Notes (EN)](https://en.papernotes.org/) · [Paper Notes (ZH)](https://papernotes.org/) · [Awesome AI Papers](https://awesome.papernotes.org/en/)
- **Core conference directories (EN)**: [NeurIPS 2026](https://en.papernotes.org/NeurIPS2026/) · [CVPR 2026](https://en.papernotes.org/CVPR2026/) · [ICLR 2026](https://en.papernotes.org/ICLR2026/) · [ICML 2026](https://en.papernotes.org/ICML2026/) · [ACL 2026](https://en.papernotes.org/ACL2026/) · [ECCV 2026](https://en.papernotes.org/ECCV2026/)
- **Browse Top 100 by topic (EN)**: [All Topics](https://en.papernotes.org/topics/) — [LLM Reasoning](https://en.papernotes.org/topics/llm_reasoning/) · [LLM Agent](https://en.papernotes.org/topics/llm_agent/) · [Multimodal VLM](https://en.papernotes.org/topics/multimodal_vlm/) · [LLM Efficiency](https://en.papernotes.org/topics/llm_efficiency/) · [LLM Safety](https://en.papernotes.org/topics/llm_safety/) · [Image Generation](https://en.papernotes.org/topics/image_generation/) · [3D Reconstruction](https://en.papernotes.org/topics/3d_reconstruction/) · [Robotics](https://en.papernotes.org/topics/robotics/) · [Autonomous Driving](https://en.papernotes.org/topics/autonomous_driving/)
- **Flagship classic deep-dives**: [Transformer](https://awesome.papernotes.org/en/era3_attention/2017_transformer/) · [FlashAttention](https://awesome.papernotes.org/en/era4_foundation_models/2022_flashattention/) · [DeepSeek-R1](https://awesome.papernotes.org/en/era5_genai_explosion/2025_deepseek_r1/) · [3DGS](https://awesome.papernotes.org/en/era5_genai_explosion/2023_3dgs/)

## ✨ Why

Today, a generalist agent asked *"what should I read on GUI agents from CVPR 2026?"* will hammer the arXiv search API and return 100+ noisy hits.

The server searches structured notes from top AI venues. Official corpus entries contain the title, summary, and background by default. Extra sections such as method and experiments are available offline only when included.

The agent calls `search_notes("GUI agent")` and gets back a ranked list of curated entries, each with a canonical `source_url` so the agent can cite the exact page.

## 🚀 Quick Start

> One-command installation requires the PyPI package and official corpus. Until both are available, try the fixture-based smoke test under [Development](#development).

Paste the following prompt into Claude Code, Codex CLI, Copilot, Cursor, or another MCP-capable agent:

> Please follow https://github.com/zhaoyang97/paper-notes-mcp/blob/main/docs/install-with-agent_en.md to install and configure the paper-notes-mcp MCP server for me.

The agent will handle corpus download, integrity checks, host configuration, and verification automatically. For manual installation and host-specific snippets (Claude Code, Codex CLI, VS Code / Copilot, Claude Desktop, Cursor, Cline, Continue, Gemini CLI, Windsurf), see [docs/manual-install_en.md](https://github.com/zhaoyang97/paper-notes-mcp/blob/main/docs/manual-install_en.md). No network calls are made by the server at runtime.

### Example workflow

```text
User: Find 3 CVPR 2025 GUI agent papers, summarize the first paper's method,
      and suggest related work.

Agent:
  1. search_notes(query="GUI agent", venue="CVPR2025", top_k=3)
     -> ranked hits with id, venue, distinctions, keywords, summary, and source_url
  2. get_note(id="CVPR2025/llm_agent/...", sections=["summary", "method"])
     -> available sections; if missing_sections lists method, see source_url
  3. find_similar(id="CVPR2025/llm_agent/...", top_k=5)
     -> related papers ranked by weighted BM25 + keyword Jaccard + area boost + MMR
```

## 🧰 What's Exposed

### Tools

| Tool               | Purpose                                                                                  |
|--------------------|------------------------------------------------------------------------------------------|
| `search_notes`     | BM25 keyword search (CJK-bigram tokenizer; venue/series, area, year, keyword, distinction filters) |
| `get_note`         | Fetch one note as structured sections (`id` or arXiv ID)                                 |
| `find_similar`     | Improved similarity (weighted BM25 + keyword Jaccard + area boost + MMR diversity)       |
| `list_papers`      | Browse the optional catalog by venue, topic, acceptance type, code and note availability |
| `get_paper_meta`   | arXiv ID → venue, subfield, bilingual note URLs and code URL                             |
| `get_topic_papers` | Browse curated cross-conference Top-100 reading lists per research topic                 |

Pass a search or similarity hit's `id` and `language_actual` as `id` and `lang` to `get_note`, including when the paper has no arXiv ID.

Every hit carries `venue` (e.g. `CVPR2025`), `venue_series` (e.g. `CVPR`), `year` (e.g. `2025`), official `distinctions` (when applicable), and curated `keywords`, so an agent can filter and cite straight from the result.

In the paper catalog, use `has_local_note` for locally readable notes or `has_published_note` for website links (`has_note` matches either). Local note IDs are returned separately for Chinese and English.

### Search facets (`search_notes`)

Besides `query`, `search_notes` accepts these optional filters (applied as a post-filter, preserving BM25 rank order):

| Param | Meaning |
|-------|---------|
| `venue` | a full venue (`CVPR2025`) **or** a series only (`CVPR` spans all years); case/punctuation-insensitive |
| `area` | subfield slug (e.g. `multimodal_vlm`), case-insensitive |
| `year` / `year_min` / `year_max` | exact or range filter on the year parsed from the venue |
| `keywords_any` / `keywords_all` | case-insensitive substring match on the keyword tags (any / all) |
| `distinction` | filter indexed honors (`oral`, `spotlight`, `highlight`, `best paper`, etc.); `query` may be omitted. Official excerpts omit honor labels. |

Chinese text additionally gets **CJK bigrams** (adjacent-character pairs, on title/summary/keywords only) to mitigate poor recall of Chinese concept terms under a single-character BM25 model.

### Resources

```text
papernotes://note/{venue}/{area}/{slug}
papernotes://topic/{topic}
papernotes://venue/{venue}
```

Every resource read auto-prepends `> Source: <canonical_url>` to the markdown body, so any LLM that surfaces the content naturally carries the citation.

### Improved `find_similar`

The comparison baseline queries BM25 with only `title + summary`. The production search uses a four-step pipeline:

1. **Weighted query**: deduplicated bag with `keywords ×3 + title ×2 + summary ×1`, stopwords stripped, capped to ~60 unique tokens.
2. **BM25 + keyword Jaccard**: BM25 top-200 → add `α · jaccard(keywords)` so curated keyword overlap can promote ~1 rank.
3. **Area / venue boost**: same-area `×1.30`, same-venue `×1.10` (configurable).
4. **MMR diversification**: λ=0.7 over title+keyword token sets to avoid near-duplicate clumps in the final top-k.

See [`src/paper_notes_mcp/services/note_service.py`](src/paper_notes_mcp/services/note_service.py) for the implementation and tunables. The first end-to-end evaluation on the full Chinese corpus (50 anchors stratified by venue × area) shows **Δarea +22.2pp, Δkeyword +2.0pp, Δproxy-recall +7.5pp vs the upstream baseline** with no diversity regression.

<a name="development"></a>

## 🛠️ Development

```bash
git clone https://github.com/zhaoyang97/paper-notes-mcp
cd paper-notes-mcp
pip install -e ".[dev]"

# Try search and note retrieval over stdio with test fixtures
python -m pytest -q tests/test_stdio_smoke.py

# Build a local corpus from any Paper-Notes docs checkout
python scripts/build_index.py --lang zh --zh-docs /path/to/Paper-Notes/docs --venues CVPR2025 --out .local-corpus

# Run the server (stdio)
PAPER_NOTES_MCP_DATA_DIR="$PWD/.local-corpus" python -m paper_notes_mcp

# Tests
pytest -q
```

## 📜 License

The code and official corpus are licensed separately:

- **Code** (`src/paper_notes_mcp/` excluding `data/`, plus `scripts/`, `tests/`): **MIT** — see [`LICENSE`](https://github.com/zhaoyang97/paper-notes-mcp/blob/main/LICENSE). Commercial use OK.
- **Official Paper Notes corpus** (distributed separately via GitHub Releases): **CC BY-NC-SA 4.0**. See [LICENSE-DATA](https://github.com/zhaoyang97/paper-notes-mcp/blob/main/LICENSE-DATA). User-supplied data remains subject to its source terms; building an index does not relicense it.

## 🔗 Related

- [Paper Notes (EN)](https://en.papernotes.org/) / [Paper Notes (ZH)](https://papernotes.org/) — browse all conference paper notes and Top-100 topic lists online
- [Awesome-Papers](https://github.com/zhaoyang97/Awesome-Papers) ([online](https://awesome.papernotes.org/en/)) — bilingual deep-dives on classic AI papers
- [Paper-Notes](https://github.com/zhaoyang97/Paper-Notes) — the upstream paper-note corpus (CC BY-NC-SA 4.0)
- [papers-with-notes](https://github.com/zhaoyang97/papers-with-notes) — flat conference paper-index lists (arXiv + Code + Notes)

## 🤝 Contributing

Issues and pull requests are welcome:

- Report bugs, search quality issues, or feature requests in [GitHub Issues](https://github.com/zhaoyang97/paper-notes-mcp/issues).
- Submit PRs for new tools, ranking improvements, tests, or documentation — see [CONTRIBUTING.md](https://github.com/zhaoyang97/paper-notes-mcp/blob/main/CONTRIBUTING.md) for local setup and guidelines.
