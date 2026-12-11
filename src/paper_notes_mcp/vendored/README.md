# Vendored manifest

This directory holds **vendored copies** of files from the upstream
[`paper_notes`](https://github.com/zhaoyang97/Paper-Notes) repository. They
are part of the `paper-notes-mcp` wheel — runtime code never imports the
upstream package.

These vendored files are maintained through a reviewed sync process in the
upstream development repository; do not edit them by hand. The per-file
manifest below records the source commit SHA and SHA-256 of each copy so
drift from upstream can be detected.

## Source

The repository and paths below record historical provenance, not a current
write target. Current note-corpus builds use the private sibling checkouts
`paper_notes_private/` and `paper_notes_en_private/`. These checkouts do not
currently contain the old parser/search source tree. Stop code sync until an
authorized upstream is identified; never fall back to a public snapshot or
change the recorded hashes merely because the note-source directories changed.

- **Upstream repo**: `Paper-Notes` (CC BY-NC-SA 4.0 for data, MIT for code)
- **Last sync commit**: `8bfc505f81ab7d6a1ea43319d06dcdac028adb8d` + uncommitted parser fix (2026-05-28)
- **Sync method**: first-time manual copy; incremental updates via
  `sync-papernotes-mcp` skill

## Per-file manifest

| Local path                         | Upstream path                    | Sync mode      | SHA-256 (this copy)                                                  |
|------------------------------------|----------------------------------|----------------|----------------------------------------------------------------------|
| `parser.py`                        | `paper_notes/src/parser.py`      | exact-copy     | `4757375c690d137922c6ca492d05cffbcb89da68bc0fb1f9d4bb980dd758c2ed`   |
| `search/indexer.py`                | `paper_notes/src/search/indexer.py` | exact-copy  | `01c097f45525cb6b135daae0909c7bec0b09d9afcb010c71c567044b2086e3f2`   |
| `search/engine.py`                 | `paper_notes/src/search/engine.py`  | exact-copy  | `3110ce348c7623bb94766705195f7fb21d188fa0b035220297e9a929f66a7a42`   |
| `search/__init__.py`               | `paper_notes/src/search/__init__.py`| exact-copy  | `c999fa55f6af8c32bcdf5d1b18d9ce9e3594849a1c751f120ab12a530c208156`   |
| `config.py`                        | `paper_notes/src/config.py`      | **divergent (trimmed)** — see file docstring | `4933269b4646d192bb382533746d0373a1d45f459a21fe62149330ba3133db09` |
| `__init__.py`                      | *(none — new)*                   | local-only     | `196390bdca7687de44d5e16e7959cac9738166d48e79fbc3f9941ecb89dcdd5b`   |

`exact-copy` files MUST be byte-identical to their upstream source at the
recorded commit. The sync skill validates this by re-hashing on every run.

`divergent` files are intentionally modified locally; the sync skill only
**reports** upstream changes for these and never auto-applies them.

## Recent sync notes

- **2026-05-28** — fixed `parse_note` to skip YAML frontmatter before scanning for
  the `# Title` heading and the metadata block. Without this, notes with the
  ~14-line SEO frontmatter that papernotes.org adds had empty `title` /
  occasionally missing `venue`/`arxiv_id`. Applied identically to upstream
  `paper_notes/src/parser.py` (uncommitted at sync time) and this vendored copy.

## Hard rules

1. No file under `src/paper_notes_mcp/` (including `services/`, `tools/`,
   `resources/`, `server.py`, …) may `import paper_notes` or `from
   paper_notes import ...`. Use `paper_notes_mcp.vendored.*` instead.
2. `scripts/` may read from sibling `../paper_notes_private/docs/` and
  `../paper_notes_en_private/docs/` at build time
   but its modules **must not be importable** by runtime code.
3. Whenever an `exact-copy` file is updated, bump its SHA-256 row above and
   update the "Last sync commit" line.
