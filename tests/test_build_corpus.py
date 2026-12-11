from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from paper_notes_mcp.registry import corpus_snapshot, index_path, markdown_dir, resolve_data_dir
from paper_notes_mcp.services.note_service import NoteService
from scripts.export_release_notes import export_release_notes
from tests.test_export_release_notes import EN, stage_note, write_review

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def test_bilingual_build_and_format_switch(tmp_path, monkeypatch):
    for name in ("paper_notes_private", "paper_notes_en_private"):
        shutil.copytree(FIXTURES / "notes", tmp_path / name / "docs")
    english = tmp_path / "paper_notes_en_private/docs/CVPR2025/llm_agent/english.md"
    english.write_text("# English GUI Agent\n\n**Keywords**: GUI agent, tools\n\n"
                       "## TL;DR\nEnglish overview.\n\n## Method\nA method.\n", encoding="utf-8")
    out = tmp_path / "data"
    monkeypatch.setenv("PAPER_NOTES_MCP_DATA_DIR", str(out))
    cmd = [sys.executable, str(ROOT / "scripts/build_index.py"), "--docs-root", str(tmp_path),
           "--out", str(out), "--lang", "all", "--catalog-dir", str(FIXTURES / "catalog")]
    subprocess.run(cmd, check=True)
    sqlite_hits = {}
    for lang in ("zh", "en"):
        path = index_path(lang)
        assert path.suffix == ".sqlite3"
        srv = NoteService.load(path, lang)
        assert {d.filepath for d in srv.engine.index.documents.values()} == {
            p.relative_to(markdown_dir(lang)).as_posix()
            for p in markdown_dir(lang).rglob("*.md")
        }
        sqlite_hits[lang] = srv.search("GUI agent")
        if lang == "en":
            note = srv.get_hit("CVPR2025/llm_agent/english.md")
            assert note and note.summary == "English overview."
            assert note.keywords == ("GUI agent", "tools")

    failed = subprocess.run([*cmd, "--venues", "unknown"], capture_output=True)
    assert failed.returncode != 0
    assert index_path("en").is_file()
    old = resolve_data_dir()
    with corpus_snapshot():
        subprocess.run([*cmd, "--format", "gzip"], check=True)
        assert resolve_data_dir() == old
        assert index_path("en").suffix == ".sqlite3"
        assert (markdown_dir("en") / "CVPR2025/llm_agent/english.md").is_file()
    assert resolve_data_dir() != old
    assert (old / "bm25_notes_en.sqlite3").is_file()
    for lang in ("zh", "en"):
        path = index_path(lang)
        assert path.suffix == ".gz"
        assert not path.with_suffix("").with_suffix(".sqlite3").exists()
        assert NoteService.load(path, lang).search("GUI agent") == sqlite_hits[lang]


def test_partial_update_keeps_other_language_and_rejects_bad_generation(tmp_path, monkeypatch):
    for name in ("paper_notes_private", "paper_notes_en_private"):
        shutil.copytree(FIXTURES / "notes", tmp_path / name / "docs")
    out = tmp_path / "data"
    monkeypatch.setenv("PAPER_NOTES_MCP_DATA_DIR", str(out))
    cmd = [sys.executable, str(ROOT / "scripts/build_index.py"), "--docs-root", str(tmp_path),
           "--out", str(out)]
    subprocess.run([*cmd, "--lang", "all"], check=True)
    old = resolve_data_dir()
    note = tmp_path / "paper_notes_private/docs/CVPR2025/llm_agent/anchor_gui_agent.md"
    note.write_text("# Updated note\n\n## Method\nUpdated body.\n", encoding="utf-8")
    subprocess.run([*cmd, "--lang", "zh"], check=True)
    current = resolve_data_dir()
    assert current != old
    assert (current / "bm25_notes_en.sqlite3").is_file()
    en_rel = "notes_en/CVPR2025/llm_agent/anchor_gui_agent.md"
    assert (current / en_rel).read_bytes() == (old / en_rel).read_bytes()
    assert "Updated body" in (markdown_dir("zh") / "CVPR2025/llm_agent/anchor_gui_agent.md").read_text()
    note.write_bytes(b"\xff")
    failed = subprocess.run([*cmd, "--lang", "zh"], capture_output=True, text=True)
    assert failed.returncode != 0
    assert "Cannot index" in failed.stderr
    assert resolve_data_dir() == current
    assert sorted(p.name for p in current.parent.iterdir()) == sorted([old.name, current.name])


NOTE_PATH = "CVPR2025/llm_agent/anchor_gui_agent.md"
BUILD = [sys.executable, str(ROOT / "scripts/build_index.py")]
PACK = [sys.executable, str(ROOT / "scripts/pack_corpus.py")]


@pytest.fixture
def release_inputs(tmp_path):
    zh, en, snapshot, out = (tmp_path / name for name in ("zh-approved", "en-approved", "snapshot", "release"))
    review = tmp_path / "review.json"
    content = (FIXTURES / "notes" / NOTE_PATH).read_bytes().replace(b"\n", b"\r\n")
    write_review(review, [
        stage_note(zh, "zh", content + b"\r\napprovedbodytoken\r\n", distribution="full"),
        stage_note(en, "en", EN),
    ])
    export_release_notes(zh, en, review, snapshot)
    cmd = [*BUILD, "--release", "--release-snapshot", str(snapshot),
           "--source-version", "fixture-v1", "--out", str(out)]
    return zh, snapshot, out, cmd


def _active(out):
    return out / ".generations" / (out / ".current").read_text().strip()


def _pack(out, dist, tag="v0.0.2"):
    return subprocess.run([*PACK, "--corpus-dir", str(out), "--out-dir", str(dist), "--tag", tag],
                          capture_output=True, text=True)


@pytest.mark.parametrize("include_optional", [False, True])
def test_release_only_indexes_and_packs_approved_content(tmp_path, release_inputs, include_optional):
    zh, _, out, cmd = release_inputs
    for name in ("paper_notes_private", "paper_notes_en_private"):
        private = tmp_path / name / "docs"
        shutil.copytree(FIXTURES / "notes", private)
        (private / NOTE_PATH).write_text("# Same Path\n\n## Method\nprivaterevisiontoken\n", encoding="utf-8")
        shutil.copytree(FIXTURES / "topics", private / "topics")
        page = private / "topics/llm_agent/index.md"
        page.write_text(page.read_text(encoding="utf-8").replace("Anchor", "privatetopictoken"), encoding="utf-8")
    private_catalog = tmp_path / "papers-with-notes-src/data"
    shutil.copytree(FIXTURES / "catalog", private_catalog)
    catalog = private_catalog / "cvpr2025.jsonl"
    catalog.write_text(catalog.read_text().replace("Anchor", "privatecatalogtoken"), encoding="utf-8")
    # Even adjacent topics under an explicit approved notes root are not implicitly exported.
    shutil.copytree(FIXTURES / "topics", zh / "topics")
    if include_optional:
        cmd += ["--catalog-dir", str(FIXTURES / "catalog"), "--topics-dir", str(FIXTURES / "topics")]
    subprocess.run(cmd, check=True, cwd=tmp_path)
    stage = _active(out)
    assert (stage / "notes_zh" / NOTE_PATH).read_bytes() == (zh / NOTE_PATH).read_bytes()
    assert b"Released background token." in (stage / "notes_en" / NOTE_PATH).read_bytes()
    for lang in ("zh", "en"):
        service = NoteService.load(stage / f"bm25_notes_{lang}.sqlite3", lang)
        assert {d.filepath for d in service.engine.index.documents.values()} == {NOTE_PATH}
        assert bool(service.search("approvedbodytoken")) == (lang == "zh")
        assert not service.search("privaterevisiontoken")
        if lang == "en":
            hit = service.get_hit(NOTE_PATH)
            assert hit.summary == "Released summary token."
            assert hit.keywords == ()
            for token in ("hiddenfrontmattertoken", "hiddenpreambletoken", "hiddenkeywordtoken",
                          "hiddengeneratedtoken", "hiddenmethodtoken", "hiddenpseudosectiontoken"):
                assert not service.search(token)

    manifest_path = stage / "release-manifest.json"
    manifest_text = manifest_path.read_text(encoding="utf-8")
    assert str(tmp_path) not in manifest_text
    manifest = json.loads(manifest_text)
    assert manifest["source_version"] == "fixture-v1"
    files = {f"notes_zh/{NOTE_PATH}", f"notes_en/{NOTE_PATH}", "bm25_notes_zh.sqlite3", "bm25_notes_en.sqlite3"}
    if include_optional:
        files.update(("papers_with_notes.jsonl", "topics.json"))
        assert "privatecatalogtoken" not in (stage / "papers_with_notes.jsonl").read_text()
        assert "privatetopictoken" not in (stage / "topics.json").read_text()
    assert manifest["files"] == {name: hashlib.sha256((stage / name).read_bytes()).hexdigest() for name in files}

    dist = tmp_path / "dist"
    result = _pack(out, dist)
    assert result.returncode == 0, result.stderr
    archive = dist / "paper-notes-corpus-v0.0.2.tar.gz"
    with tarfile.open(archive, "r:gz") as tf:
        assert set(tf.getnames()) == files | {"LICENSE-DATA"}
        for name in files:
            with tf.extractfile(name) as stream:
                assert hashlib.sha256(stream.read()).hexdigest() == manifest["files"][name]
    assert archive.with_suffix(".gz.sha256").read_text().split() == [
        hashlib.sha256(archive.read_bytes()).hexdigest(), archive.name,
    ]
    # A local update to the same corpus does not retain release provenance.
    subprocess.run([*BUILD, "--zh-docs", str(zh), "--out", str(out)], check=True)
    assert not (_active(out) / "release-manifest.json").exists()
    assert "no release build manifest" in _pack(out, dist).stderr


def test_release_requires_explicit_inputs_and_fresh_output(tmp_path, release_inputs):
    zh, snapshot, out, cmd = release_inputs
    bare = [*BUILD, "--release", "--out", str(out)]
    for invalid in (bare, [*cmd, "--lang", "en"], [*cmd, "--docs-root", str(tmp_path)],
                    [*cmd, "--source-version", str(tmp_path)], [*cmd, "--zh-docs", str(zh)],
                    [*cmd, "--venues", "CVPR2025"], [*cmd, "--release-snapshot", str(zh)]):
        assert subprocess.run(invalid, capture_output=True).returncode != 0
        assert not out.exists()
    private = tmp_path / "paper_notes_en_private/docs"
    shutil.copytree(snapshot, private)
    result = subprocess.run([*cmd, "--release-snapshot", str(private)], capture_output=True, text=True)
    assert result.returncode != 0 and "not release paths" in result.stderr
    out.mkdir()
    sentinel = out / "papers_with_notes.jsonl"
    sentinel.write_text("old corpus\n")
    result = subprocess.run(cmd, capture_output=True, text=True)
    assert result.returncode != 0 and "fresh output directory" in result.stderr
    assert list(out.iterdir()) == [sentinel]
    assert sentinel.read_text() == "old corpus\n"


def _symlink(link, target, *, directory=False):
    try:
        link.symlink_to(target, target_is_directory=directory)
    except (NotImplementedError, OSError):
        pytest.skip("symlinks are unavailable")


def test_release_rejects_linked_optional_input(tmp_path, release_inputs):
    _, _, out, cmd = release_inputs
    catalog = tmp_path / "catalog"
    catalog.mkdir()
    _symlink(catalog / "cvpr2025.jsonl", FIXTURES / "catalog/cvpr2025.jsonl")
    result = subprocess.run([*cmd, "--catalog-dir", str(catalog)], capture_output=True, text=True)
    assert result.returncode != 0 and "without links" in result.stderr
    assert not out.exists()


@pytest.mark.parametrize("tamper", ["extra", "added_note", "unindexed", "missing", "modified", "symlink", "hardlink", "pointer"])
def test_pack_rejects_tampered_generation(tmp_path, release_inputs, tamper):
    _, _, out, cmd = release_inputs
    subprocess.run(cmd, check=True)
    stage = _active(out)
    note = stage / "notes_zh" / NOTE_PATH
    if tamper == "extra":
        (stage / "notes_en" / "unexpected.txt").touch()
    elif tamper in {"added_note", "unindexed"}:
        extra = note.with_name("unrecorded.md")
        extra.write_bytes(note.read_bytes())
        if tamper == "unindexed":
            manifest_file = stage / "release-manifest.json"
            manifest = json.loads(manifest_file.read_text())
            manifest["files"][extra.relative_to(stage).as_posix()] = hashlib.sha256(extra.read_bytes()).hexdigest()
            manifest_file.write_text(json.dumps(manifest))
    elif tamper == "missing":
        shutil.rmtree(stage / "notes_en")
    elif tamper == "modified":
        note.write_bytes(note.read_bytes() + b"modified")
    elif tamper == "symlink":
        target = tmp_path / "external.md"
        note.rename(target)
        _symlink(note, target)
    elif tamper == "hardlink":
        os.link(note, tmp_path / "hardlink.md")
    else:
        target = tmp_path / "pointer"
        pointer = out / ".current"
        pointer.rename(target)
        _symlink(pointer, target)
    dist = tmp_path / "dist"
    result = _pack(out, dist)
    assert result.returncode != 0, result.stdout
    assert not dist.exists() or not list(dist.iterdir())


@pytest.mark.parametrize("tamper", ["extra", "missing", "modified", "rehashed", "symlink"])
def test_release_rejects_snapshot_drift(release_inputs, tamper):
    _, snapshot, out, cmd = release_inputs
    note = snapshot / "notes_en" / NOTE_PATH
    if tamper == "extra":
        note.with_name("unrecorded.md").write_bytes(note.read_bytes())
    elif tamper == "missing":
        note.unlink()
    elif tamper in {"modified", "rehashed"}:
        note.write_bytes(note.read_bytes() + b"\n## Method\nOut of scope.\n")
        if tamper == "rehashed":
            manifest_file = snapshot / "release-notes-manifest.json"
            manifest = json.loads(manifest_file.read_text())
            entry = next(entry for entry in manifest["notes"] if entry["language"] == "en")
            entry["export_sha256"] = hashlib.sha256(note.read_bytes()).hexdigest()
            manifest_file.write_text(json.dumps(manifest))
    else:
        target = snapshot.parent / "external.md"
        note.rename(target)
        _symlink(note, target)
    result = subprocess.run(cmd, capture_output=True, text=True)
    assert result.returncode != 0
    assert not (out / ".current").exists()


def test_pack_rejects_flat_unmarked_and_unsafe_tag(tmp_path):
    out = tmp_path / "flat"
    out.mkdir()
    (out / "bm25_notes_zh.sqlite3").touch()
    dist = tmp_path / "dist"
    assert "not a flat corpus" in _pack(out, dist).stderr
    assert "Invalid archive tag" in _pack(out, dist, "x/../../outside").stderr
    assert not dist.exists()
