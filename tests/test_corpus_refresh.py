from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from paper_notes_mcp.registry import get_note_service, get_paper_list
from paper_notes_mcp.services.cjk_index import CJKSearchIndex
from paper_notes_mcp.services.sqlite_index import write_index
from paper_notes_mcp.vendored.search.indexer import IndexDocument


def make_index(path: Path, size: int) -> None:
    index = CJKSearchIndex()
    for i in range(size):
        index.documents[i] = IndexDocument(
            i, f"CVPR2025/area/{i}.md", f"Note {i}", "CVPR2025", "area",
            "", "", [], doc_length=1,
        )
    index.inverted_index["vision"] = [(size - 1, 1)]
    index.total_docs = size
    index.avg_doc_length = 1
    write_index(index, path)


def test_running_search_and_registry_keep_distinct_sqlite_snapshots(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPER_NOTES_MCP_DATA_DIR", str(tmp_path))
    active = tmp_path / "bm25_notes_zh.sqlite3"
    candidate = tmp_path / "candidate.sqlite3"
    make_index(active, 2)
    old = get_note_service()
    assert old.search("vision")[0].title == "Note 1"
    make_index(candidate, 3)
    candidate.replace(active)
    assert get_note_service().search("vision")[0].title == "Note 2"
    assert old.search("vision")[0].title == "Note 1"


def test_catalog_reload_preserves_old_snapshot(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPER_NOTES_MCP_DATA_DIR", str(tmp_path))
    path = tmp_path / "papers_with_notes.jsonl"
    path.write_text('{"year":2025,"title":"Old","id":"a","arxiv_id":""}\n')
    old = get_paper_list()
    candidate = tmp_path / "catalog.tmp"
    candidate.write_text('{"year":2025,"title":"New","id":"b","arxiv_id":""}\n')
    candidate.replace(path)
    assert get_paper_list().papers[0]["title"] == "New"
    assert old.papers[0]["title"] == "Old"


def test_check_data_checks_every_note_and_accepts_english_only(tmp_path):
    make_index(tmp_path / "bm25_notes_en.sqlite3", 2)
    mirror = tmp_path / "notes_en/CVPR2025/area"
    mirror.mkdir(parents=True)
    for i in range(2):
        (mirror / f"{i}.md").write_text(f"# Note {i}\n", encoding="utf-8")
    cmd = [sys.executable, "-m", "paper_notes_mcp", "--check-data"]
    env = {**os.environ, "PAPER_NOTES_MCP_DATA_DIR": str(tmp_path)}
    success = subprocess.run(cmd, env=env, capture_output=True, text=True, check=True)
    assert "2 en notes" in success.stdout
    (mirror / "1.md").unlink()
    failure = subprocess.run(cmd, env=env, capture_output=True, text=True)
    assert failure.returncode == 1
    assert "1 indexed notes missing or invalid" in failure.stderr
    assert "CVPR2025/area/1.md" in failure.stderr

    for reason, body in (("empty Markdown", b" \n"), ("invalid UTF-8", b"\xff")):
        (mirror / "1.md").write_bytes(body)
        failure = subprocess.run(cmd, env=env, capture_output=True, text=True)
        assert failure.returncode == 1
        assert reason in failure.stderr

    (mirror / "1.md").write_text("# Note 1\n", encoding="utf-8")
    catalog = tmp_path / "papers_with_notes.jsonl"
    catalog.write_text('{"year":2025,"title":"Ok","id":"a","arxiv_id":""}\n', encoding="utf-8")
    ok = subprocess.run(cmd, env=env, capture_output=True, text=True, check=True)
    assert "1 catalog rows" in ok.stdout

    catalog.write_text("{not valid json\n", encoding="utf-8")
    bad = subprocess.run(cmd, env=env, capture_output=True, text=True)
    assert bad.returncode == 1
    assert "Corpus check failed" in bad.stderr
