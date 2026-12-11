"""Shared fixtures: build a tiny in-memory BM25 index from the bundled
fixture markdown files in ``tests/fixtures/notes/`` and inject it into the
runtime registry so all tools / resources see it transparently.

The data-dir / docs-dir env vars are set at **module load time** (NOT in a
fixture), because the vendored parser captures ``DOCS_DIR`` at import time
via ``from .config import DOCS_DIR``. Setting the env var later wouldn't
propagate.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURE_NOTES = Path(__file__).parent / "fixtures" / "notes"
FIXTURE_DATA = Path(__file__).parent / "fixtures" / ".data"

# IMPORTANT: set BEFORE pytest imports any paper_notes_mcp module.
# vendored.parser does `from .config import DOCS_DIR` at top-level, which
# snapshots the value at import time — too late if we waited for a fixture.
os.environ["PAPER_NOTES_DOCS_DIR"] = str(FIXTURE_NOTES)
os.environ["PAPER_NOTES_MCP_DATA_DIR"] = str(FIXTURE_DATA)


@pytest.fixture(scope="session", autouse=True)
def fixture_data_dir() -> Path:
    """Build the tiny BM25 index + markdown mirror once per session."""
    if FIXTURE_DATA.exists():
        shutil.rmtree(FIXTURE_DATA)
    FIXTURE_DATA.mkdir(parents=True, exist_ok=True)

    from paper_notes_mcp.services.cjk_index import CJKSearchIndex

    idx = CJKSearchIndex()
    idx.build(docs_dir=FIXTURE_NOTES)
    out = FIXTURE_DATA / "bm25_notes_zh.json"
    idx.save(out)

    # Mirror markdown into notes_zh/ so resource reads work
    mirror = FIXTURE_DATA / "notes_zh"
    if mirror.exists():
        shutil.rmtree(mirror)
    mirror.mkdir(parents=True)
    for md in FIXTURE_NOTES.rglob("*.md"):
        rel = md.relative_to(FIXTURE_NOTES)
        dst = mirror / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(md, dst)

    from paper_notes_mcp.services.paper_list import export_catalog
    from paper_notes_mcp.services.topic_service import export_topics

    export_catalog(FIXTURE_NOTES.parent / "catalog", FIXTURE_DATA / "papers_with_notes.jsonl")
    export_topics(FIXTURE_NOTES.parent / "topics", FIXTURE_DATA / "topics.json")

    # Reset any cached service the registry may have built earlier
    from paper_notes_mcp.registry import reset_cache
    reset_cache()

    yield FIXTURE_DATA

    # Don't delete on teardown — useful for diagnosing failures.


@pytest.fixture
def note_service():
    from paper_notes_mcp.registry import get_note_service
    return get_note_service(lang="zh")
