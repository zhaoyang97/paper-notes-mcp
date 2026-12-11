# Paper Notes MCP developer guide

This standalone Python project serves local paper notes through MCP over stdio. The `papernotes-mcp` Python distribution ships code only; corpus data is installed separately.

## Develop and verify

From the repository root in an activated Python 3.10+ virtual environment:

```bash
python -m pip install -e '.[dev]' build
python -m pytest
python -m ruff check .
python scripts/smoke_release_wheel.py --fixture
```

Tests use the bundled `tests/fixtures/` data. The wheel smoke also installs Python dependencies and exercises the installed CLI over stdio. No production corpus or account access is needed for development.

## Repository boundaries

- `src/paper_notes_mcp/`: CLI, MCP tools/resources, indexing, and corpus installation.
- `scripts/`: corpus build and release checks. Keep release data out of Git and out of the wheel and sdist.
- `src/paper_notes_mcp/notes/` and `search/`: first-party Markdown parsing and search internals, originally written by the Paper Notes maintainer and maintained here under MIT. Keep runtime imports self-contained.
- `tests/`: add fixture-based regression coverage for behavior changes. Preserve compatibility with locally built and previously installed corpora.

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidelines, [docs/release.md](docs/release.md) for corpus approval and publishing, and [SECURITY.md](SECURITY.md) for vulnerability reporting. Do not tag, upload data, or trigger a release without explicit maintainer approval.
