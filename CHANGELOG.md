# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.0.2] — Unreleased

- Maintain note parsing and search directly in the MCP package. Existing corpus formats remain supported.

- Publish the code-only `papernotes-mcp` distribution only after verifying the approved GitHub Release corpus.
- Build distributable indexes and Markdown exclusively from explicitly approved snapshots. Preserve both Markdown mirrors in local builds.
- Require SHA-256 verification before corpus installation and validate index postings before activation. Reuse an identical healthy installation and provide offline cleanup for old generations.
- Keep alternate-edition note lookup within the original venue and cite the edition actually returned.

## [0.0.1] — 2026-12-11 (private release)

### Added

- Add `--download-data` CLI flow to fetch, SHA-256 verify, and atomically
  activate prebuilt corpus archives from GitHub Releases into the per-user
  cache directory (`~/.cache/paper-notes-mcp/corpus` on POSIX,
  `%LOCALAPPDATA%\paper-notes-mcp\corpus` on Windows).
- Add `scripts/pack_corpus.py` to package the active corpus generation and
  `LICENSE-DATA` into a `.tar.gz` + `.sha256` release asset.
- Allow external users to build a local corpus from any note checkout via
  `scripts/build_index.py --zh-docs` / `--en-docs`.
- Add curated cross-conference topic reading lists: `scripts/build_index.py`
  compiles `topics/` pages into `topics.json`, exposed via the new
  `get_topic_papers` tool and `papernotes://topic/{topic}` resource.
- Add automated PyPI + GitHub Release workflow (`.github/workflows/release.yml`),
  MCP Registry manifest (`server.json`), and open-source community templates.

### Changed

- Stop packaging `notes_en/` Markdown mirrors (English remains searchable via
  `bm25_notes_en.sqlite3`) and truncate unpublished Chinese notes before the
  Method section when building the local corpus.
- Support bidirectional `zh <-> en` fallback across tools and resources in
  single-language deployments, without silently falling back for `classic`.
- Build `find_similar` weighted queries per field so CJK bigrams are only formed
  within real phrases instead of across repeated or reordered tokens.
- Publish complete corpus generations with one atomic pointer switch; each
  MCP request keeps its own generation during a rebuild.
- Remove unused Phase 1 `ClassicPaperService` stub and align dual-license
  notices with separate corpus archive distribution.

### Fixed

- Validate `papers_with_notes.jsonl` during `--check-data`, harden
  `papernotes://note/` file resolution and read error handling, and hardlink
  unchanged files across corpus generations when supported.
- Reject empty and invalid UTF-8 notes during corpus validation.
- Match paper metadata by venue and arXiv ID to avoid mixing conference records.
- Keep ranking metadata and SQLite postings on the same snapshot; reload the
  catalog and index on file replacement.
- Validate every installed Markdown note with `--check-data`. Report local
  and published note availability separately in the paper catalog.
- Report the package version during the MCP handshake and preserve fenced
  code blocks when extracting note sections. Fall back to Chinese when an
  indexed English note is missing its Markdown and a Chinese copy is available.

### Pre-release changes (2026-12-10)

- Separate code distribution from local corpus preparation. CI installs a
  wheel and exercises the installed server over stdio.
- Build versioned SQLite indexes by default, reading postings on demand;
  legacy gzip and JSON indexes remain supported.
- Build both language mirrors and indexes together with portable note paths.
- Return reusable note IDs and actual result languages. Use the conference
  catalog for paper filters and code links, including papers with no note.

### Fixed

- **`get_paper_meta` now normalises the arxiv id before lookup.** A leading
  `arXiv:` / `arxiv:` prefix, a trailing version suffix (`v1` / `v2` / …) and
  surrounding whitespace are stripped, so `"arXiv:2503.12345v2"` and
  `" 2503.12345 "` resolve to the same note as the bare `2503.12345`. The
  returned `arxiv_id` is the normalised bare form. Regression-tested.
- **`get_note(lang="en")` no longer crashes in a zh-only deployment.** The
  English mirror is partial/optional, but the handler called
  `get_note_service("en")` unconditionally, which raised `FileNotFoundError`
  when no en index was bundled — the zh fallback was unreachable. It now loads
  the requested language defensively and degrades to zh when the en index or
  note is missing. Regression-tested.

### Changed

- **Empty facet args behave like no facets.** `search_notes` (via
  `NoteService.search`) now normalises empty strings / empty lists
  (`venue=""`, `keywords_any=[]`, …) to `None`, so they no longer trigger the
  deepened-candidate-pool path for a filter that matches everything anyway.
- **De-duplicated query tokenization.** `NoteService._tokenize_for_query` now
  delegates to the vendored `SearchIndex.tokenize` instead of re-implementing
  the same regex pipeline, so query-time and index-time tokenization can't
  drift. No behaviour change.

## [0.0.1-alpha] — 2026-05-28 (initial MVP; originally drafted as 0.1.0)

### Added — Phase 0 MVP

- Vendored `paper_notes/src/{search, parser, config}` into
  `src/paper_notes_mcp/vendored/` with import paths rewired to
  `paper_notes_mcp.vendored.*` — runtime code has zero external-package imports.
- `scripts/build_index.py` builds BM25 indexes from a sibling `paper_notes/`
  (and `awesome-papers/`) checkout; `scripts/eval_find_similar.py` evaluates the
  improved `find_similar` against the upstream baseline.
- 5 L1 MCP tools: `search_notes`, `get_note`, `find_similar` (improved v2
  algorithm), `list_papers` (Phase 1 stub), `get_paper_meta`.
- 2 resource URIs: `papernotes://note/{venue}/{area}/{slug}` and
  `papernotes://venue/{venue}`; both auto-prepend `> Source: <url>` to the
  returned markdown for adaptive-SEO citation.
- FastMCP server entry point: `paper-notes-mcp` CLI runs over stdio.
- Test suite covering tool-return schemas, `find_similar` ranking, resource
  Source-line injection, and vendored-import isolation.

### Notes

- `find_similar` v2 vs the upstream `SearchEngine.similar_notes`, evaluated on
  the full Chinese corpus (50 anchors stratified across venue × area):
  **Δarea +22.2pp / Δkeyword +2.0pp / Δproxy-recall +7.5pp**, no diversity
  regression.
