# Contributing to paper-notes-mcp

Thank you for your interest in contributing to `paper-notes-mcp`!

## Development setup

```bash
git clone https://github.com/zhaoyang97/paper-notes-mcp.git
cd paper-notes-mcp
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Running tests and checks

The test suite is self-contained and uses fixtures under `tests/fixtures/` so no external corpus or network access is required:

```bash
pytest -q
ruff check .
bash scripts/check_installed_wheel.sh
```

## Guidelines

- Keep runtime dependencies minimal (`mcp` + standard library).
- Do not commit corpus data (`*.sqlite3`, `bm25_*.json*`, `notes_*/`, `papers_with_notes.jsonl`, `topics.json`) into Git.
- Do not hand-edit files under `src/paper_notes_mcp/vendored/` unless syncing from upstream and updating `src/paper_notes_mcp/vendored/README.md`.
- Add regression tests for bug fixes and new CLI/tool options.
- Write commit messages and pull request descriptions in clear English.

## Releases

See the [maintainer release runbook](docs/release.md) for corpus approval, release checks, and Trusted Publishing. A version tag alone does not publish to PyPI.

## Licensing

Contributions to the source code are accepted under the **MIT License** (see [LICENSE](LICENSE)). Corpus data from Paper-Notes is separately licensed under **CC BY-NC-SA 4.0** (see [LICENSE-DATA](LICENSE-DATA)).
