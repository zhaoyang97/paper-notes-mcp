#!/usr/bin/env bash
set -eu

repo=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/sources/paper_notes_private" "$work/sources/paper_notes_en_private"
cp -R "$repo/tests/fixtures/notes" "$work/sources/paper_notes_private/docs"
cp -R "$repo/tests/fixtures/notes" "$work/sources/paper_notes_en_private/docs"
python "$repo/scripts/build_index.py" --lang all --docs-root "$work/sources" \
    --catalog-dir "$repo/tests/fixtures/catalog" --out "$work/corpus"
python -m build --wheel --outdir "$work/dist" "$repo"
python - "$work"/dist/*.whl <<'PYWHEEL'
from sys import argv
from zipfile import ZipFile

with ZipFile(argv[1]) as wheel:
    assert not any(p.startswith("paper_notes_mcp/data/") for p in wheel.namelist())
PYWHEEL
python -m venv "$work/venv"
"$work/venv/bin/python" -m pip install "$work"/dist/*.whl pytest pytest-asyncio
cp -R "$repo/tests" "$work/tests"
cd "$work"
PAPER_NOTES_MCP_DATA_DIR="$work/corpus" "$work/venv/bin/papernotes-mcp" --check-data
PAPER_NOTES_MCP_SMOKE_CORPUS="$work/corpus" "$work/venv/bin/python" -m pytest \
    "$work/tests/test_stdio_smoke.py"
