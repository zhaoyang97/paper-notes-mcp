from __future__ import annotations

import hashlib
import os
import shutil
import sqlite3
import struct
import subprocess
import sys
import tarfile
from contextlib import closing
from pathlib import Path

import pytest

from paper_notes_mcp.registry import reset_cache, resolve_data_dir
from paper_notes_mcp.services import corpus_download
from paper_notes_mcp.services.corpus_download import _safe_extract_tar, download_corpus
from paper_notes_mcp.services.corpus_layout import (
    CURRENT,
    GENERATIONS,
    active_generation,
    prune_generations,
)
from paper_notes_mcp.services.corpus_validation import validate_corpus
from scripts.export_release_notes import export_release_notes
from tests.test_export_release_notes import EN, NOTE_PATH, stage_note, write_review

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def test_build_reviewed_snapshot_pack_and_download(tmp_path, monkeypatch):
    zh, en, snapshot, built = (tmp_path / name for name in ("zh", "en", "snapshot", "built"))
    review = tmp_path / "review.json"
    write_review(review, [
        stage_note(zh, "zh", (FIXTURES / "notes" / NOTE_PATH).read_bytes(), distribution="full"),
        stage_note(en, "en", EN),
    ])
    export_release_notes(zh, en, review, snapshot)
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "build_index.py"),
            "--release",
            "--release-snapshot",
            str(snapshot),
            "--source-version",
            "fixture-v1",
            "--catalog-dir",
            str(FIXTURES / "catalog"),
            "--topics-dir",
            str(FIXTURES / "topics"),
            "--out",
            str(built),
        ],
        check=True,
    )

    dist_dir = tmp_path / "dist"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "pack_corpus.py"),
            "--corpus-dir",
            str(built),
            "--out-dir",
            str(dist_dir),
            "--tag",
            "test",
        ],
        check=True,
    )
    archive = dist_dir / "paper-notes-corpus-test.tar.gz"
    sha_file = dist_dir / "paper-notes-corpus-test.tar.gz.sha256"
    assert archive.is_file()
    assert sha_file.is_file()
    expected_sha = sha_file.read_text(encoding="utf-8").split()[0]

    installed = tmp_path / "installed"
    cmd = [
        sys.executable,
        "-m",
        "paper_notes_mcp",
        "--download-data",
        "--data-dir",
        str(installed),
        "--corpus-url",
        archive.as_uri(),
        "--corpus-sha256",
        expected_sha,
    ]
    ok = subprocess.run(cmd, capture_output=True, text=True, check=True)
    assert "Corpus installed" in ok.stdout
    assert "zh notes" in ok.stdout
    assert "en notes" in ok.stdout
    generation = active_generation(installed)
    assert (generation / "notes_zh" / NOTE_PATH).read_bytes() == (zh / NOTE_PATH).read_bytes()
    assert b"Released background token." in (generation / "notes_en" / NOTE_PATH).read_bytes()
    assert b"hiddenmethodtoken" not in (generation / "notes_en" / NOTE_PATH).read_bytes()
    assert not (generation / "release-notes-manifest.json").exists()

    inconsistent = tmp_path / "inconsistent"
    shutil.copytree(generation, inconsistent, ignore=shutil.ignore_patterns(".*"))
    extra = (inconsistent / "notes_en" / NOTE_PATH).with_name("unindexed.md")
    extra.write_text("# Unindexed fixture\n", encoding="utf-8")
    inconsistent_archive = tmp_path / "inconsistent.tar.gz"
    inconsistent_digest = _archive(inconsistent, inconsistent_archive)
    with pytest.raises(ValueError, match="Markdown mirror and index file sets differ"):
        download_corpus(installed, url=inconsistent_archive.as_uri(), expected_sha256=inconsistent_digest)
    assert active_generation(installed) == generation

    legacy = tmp_path / "legacy"
    shutil.copytree(generation, legacy, ignore=shutil.ignore_patterns(".*", "notes_en"))
    legacy_archive = tmp_path / "legacy.tar.gz"
    legacy_digest = _archive(legacy, legacy_archive)
    legacy_install = tmp_path / "legacy-install"
    download_corpus(legacy_install, url=legacy_archive.as_uri(), expected_sha256=legacy_digest)
    assert "1 en indexed (no markdown mirror)" in validate_corpus(active_generation(legacy_install))
    archive_away = archive.with_suffix(".away")
    archive.rename(archive_away)
    repeated = subprocess.run(cmd, capture_output=True, text=True, check=True)
    assert "Corpus already installed" in repeated.stdout
    assert active_generation(installed) == generation
    assert list((installed / GENERATIONS).iterdir()) == [generation]
    archive_away.rename(archive)

    check = subprocess.run(
        [sys.executable, "-m", "paper_notes_mcp", "--check-data"],
        env={**os.environ, "PAPER_NOTES_MCP_DATA_DIR": str(installed)},
        capture_output=True,
        text=True,
        check=True,
    )
    assert "Corpus ready:" in check.stdout

    # Reject corrupted SHA-256 without overwriting the active generation.
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        download_corpus(
            installed,
            url=archive.as_uri(),
            expected_sha256="0" * 64,
        )

    # Verify default cache directory resolution when PAPER_NOTES_MCP_DATA_DIR is unset.
    monkeypatch.delenv("PAPER_NOTES_MCP_DATA_DIR", raising=False)
    cache_root = tmp_path / "xdg"
    monkeypatch.setenv("XDG_CACHE_HOME", str(cache_root))
    default_target = cache_root / "paper-notes-mcp" / "corpus"
    download_corpus(default_target, url=archive.as_uri(), expected_sha256=expected_sha)
    reset_cache()
    if sys.platform != "win32":
        assert resolve_data_dir().is_relative_to(default_target.resolve())


def test_safe_extract_tar_rejects_traversal(tmp_path):
    bad_tar = tmp_path / "evil.tar.gz"
    payload = tmp_path / "payload.txt"
    payload.write_text("oops", encoding="utf-8")
    with tarfile.open(bad_tar, "w:gz") as tf:
        tf.add(payload, arcname="../escape.txt")
    with pytest.raises(ValueError, match="traversal"):
        _safe_extract_tar(bad_tar, tmp_path / "out")


def _release(tag, *names, **kwargs):
    return {
        "tag_name": tag,
        "assets": [{"name": name, "browser_download_url": f"https://example.test/{name}"} for name in names],
        **kwargs,
    }


def test_release_selection_skips_code_only_incomplete_and_prerelease(monkeypatch):
    archive = "paper-notes-corpus-v1.tar.gz"
    release = _release("v1", archive, archive + ".sha256")
    releases = [
        _release("v5", "source.tar.gz", "SHA256SUMS"),
        _release("v4", "paper-notes-corpus-other.tar.gz", "paper-notes-corpus-other.tar.gz.sha256"),
        _release("v3", "paper-notes-corpus-v3.tar.gz"),
        _release("v2", "paper-notes-corpus-v2.tar.gz", "paper-notes-corpus-v2.tar.gz.sha256", prerelease=True),
        release,
    ]
    monkeypatch.setattr(corpus_download, "_fetch_json", lambda url: releases)
    assert corpus_download.resolve_release_asset() == (
        "v1", archive, f"https://example.test/{archive}", f"https://example.test/{archive}.sha256",
    )


@pytest.mark.parametrize("missing", ["archive", "checksum"])
def test_explicit_tag_requires_exact_archive_and_checksum(monkeypatch, missing):
    archive = "paper-notes-corpus-v1.tar.gz"
    names = [archive + ".sha256" if missing == "archive" else archive, "SHA256SUMS"]
    monkeypatch.setattr(corpus_download, "_fetch_json", lambda url: _release("v1", *names))
    with pytest.raises(FileNotFoundError, match="missing the required asset"):
        corpus_download.resolve_release_asset(tag="v1")


@pytest.mark.parametrize("line,error", [
    ("{digest}\n", "exactly one"),
    ("{digest}  unrelated.tar.gz\n", "exactly one"),
    ("{digest}  folder/{archive}\n", "exactly one"),
    ("xxxx  {archive}\n", "Invalid SHA-256"),
    ("{digest} *{archive}\n{digest}  {archive}\n", "exactly one"),
])
def test_release_rejects_bad_sidecar(tmp_path, monkeypatch, line, error):
    archive = "paper-notes-corpus-v1.tar.gz"
    sidecar = tmp_path / (archive + ".sha256")
    sidecar.write_text(line.format(digest="a" * 64, archive=archive), encoding="ascii")
    monkeypatch.setattr(corpus_download, "resolve_release_asset", lambda **kw: (
        "v1", archive, (tmp_path / archive).as_uri(), sidecar.as_uri(),
    ))
    with pytest.raises(ValueError, match=error):
        download_corpus(tmp_path / "install", tag="v1", expected_sha256="a" * 64)
    assert not (tmp_path / "install").exists()


def test_explicit_release_digest_must_match_sidecar(tmp_path, monkeypatch):
    archive = "paper-notes-corpus-v1.tar.gz"
    sidecar = tmp_path / (archive + ".sha256")
    sidecar.write_text(f"{'a' * 64}  {archive}\n", encoding="ascii")
    monkeypatch.setattr(corpus_download, "resolve_release_asset", lambda **kw: (
        "v1", archive, (tmp_path / archive).as_uri(), sidecar.as_uri(),
    ))
    with pytest.raises(ValueError, match="mismatch between the explicit digest and sidecar"):
        download_corpus(tmp_path / "install", tag="v1", expected_sha256="b" * 64)


@pytest.mark.parametrize("digest,error", [
    (None, "require --corpus-sha256"), ("0" * 63, "Invalid SHA-256"), ("g" * 64, "Invalid SHA-256"),
])
def test_direct_url_requires_valid_digest_before_io(tmp_path, digest, error):
    with pytest.raises(ValueError, match=error):
        download_corpus(tmp_path / "install", url=(tmp_path / "absent.tar.gz").as_uri(), expected_sha256=digest)
    assert not (tmp_path / "install").exists()


@pytest.fixture
def notes_only(tmp_path):
    stage = tmp_path / "stage"
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_index.py"), "--lang", "zh",
         "--zh-docs", str(FIXTURES / "notes"), "--out", str(stage)],
        check=True,
    )
    return active_generation(stage)


def _archive(source, target):
    with tarfile.open(target, "w:gz") as tf:
        tf.add(source, arcname="fixture")
    return hashlib.sha256(target.read_bytes()).hexdigest()


@pytest.mark.parametrize("assignment,error", [
    (("pairs", b"bad"), "postings BLOB"),
    (("df", 0), "document frequency"),
    (("pairs", struct.pack("<II", 2**32 - 1, 1)), "postings reference"),
    (("pairs", struct.pack("<II", 0, 0)), "term frequency"),
    (("pairs", struct.pack("<IIII", 0, 1, 0, 1)), "duplicate postings reference"),
])
def test_bad_postings_are_rejected_by_check_and_install(tmp_path, notes_only, assignment, error):
    installed = tmp_path / "install"
    good = tmp_path / "good.tar.gz"
    digest = _archive(notes_only, good)
    download_corpus(installed, url=good.as_uri(), expected_sha256=digest)
    current = active_generation(installed)

    index_path = notes_only / "bm25_notes_zh.sqlite3"
    with closing(sqlite3.connect(index_path)) as db, db:
        term, pairs = db.execute("SELECT term, pairs FROM postings WHERE df = 1 LIMIT 1").fetchone()
        (doc_id, _), = struct.iter_unpack("<II", pairs)
        column, value = assignment
        if error == "term frequency":
            value = struct.pack("<II", doc_id, 0)
        if error.startswith("duplicate"):
            value = struct.pack("<IIII", doc_id, 1, doc_id, 1)
            db.execute("UPDATE postings SET df = 2 WHERE term = ?", (term,))
        db.execute(f"UPDATE postings SET {column} = ? WHERE term = ?", (value, term))
    bad = tmp_path / "bad.tar.gz"
    digest = _archive(notes_only, bad)
    with pytest.raises(ValueError, match=error):
        download_corpus(installed, url=bad.as_uri(), expected_sha256=digest)
    assert active_generation(installed) == current
    assert list((installed / GENERATIONS).iterdir()) == [current]
    check = subprocess.run(
        [sys.executable, "-m", "paper_notes_mcp", "--check-data", "--data-dir", str(notes_only)],
        capture_output=True, text=True,
    )
    assert check.returncode == 1
    assert error in check.stderr


def test_matching_digest_does_not_reuse_corrupted_generation(tmp_path, notes_only):
    archive = tmp_path / "fixture.tar.gz"
    digest = _archive(notes_only, archive)
    root = tmp_path / "install"
    first = download_corpus(root, url=archive.as_uri(), expected_sha256=digest)
    old = active_generation(root)
    next((old / "notes_zh").rglob("*.md")).unlink()
    second = download_corpus(root, url=archive.as_uri(), expected_sha256=digest)
    assert second["generation"] != first["generation"]
    assert old.is_dir(), "online installs must never remove generations"


def test_legacy_json_postings_are_checked(notes_only):
    import gzip
    import json

    from paper_notes_mcp.notes.parser import scan_all_notes
    from paper_notes_mcp.search.index import SearchIndex

    mirror = notes_only / "notes_zh"
    idx = SearchIndex()
    idx.build_from_notes(scan_all_notes(mirror))
    assert all(not Path(doc.filepath).is_absolute() for doc in idx.documents.values())
    legacy = notes_only / "bm25_notes_zh.json.gz"
    (notes_only / "bm25_notes_zh.sqlite3").unlink()
    idx.save(legacy)
    assert validate_corpus(notes_only)
    data = json.loads(gzip.decompress(legacy.read_bytes()))
    term = next(iter(data["inverted_index"]))
    data["inverted_index"][term].append([2**32 - 1, 1])
    legacy.write_bytes(gzip.compress(json.dumps(data).encode()))
    with pytest.raises(ValueError, match="postings reference"):
        validate_corpus(notes_only)


def test_offline_prune_preview_lock_and_apply(tmp_path):
    root = tmp_path / "install"
    generations = root / GENERATIONS
    generations.mkdir(parents=True)
    active, oldest, newest, second_newest = (generations / (char * 32) for char in "abcd")
    for i, path in enumerate((active, oldest, second_newest, newest), 1):
        path.mkdir()
        os.utime(path, (i, i))
    (root / CURRENT).write_text(active.name + "\n", encoding="ascii")
    flat_index = root / "bm25_notes_zh.json"
    flat_index.touch()
    unknown = generations / "not-managed"
    unknown.mkdir()
    cmd = [sys.executable, "-m", "paper_notes_mcp", "--prune-data", "--data-dir", str(root)]
    missing = subprocess.run(cmd, capture_output=True, text=True)
    assert missing.returncode == 2
    assert "Stop all MCP servers and corpus packaging tasks" in missing.stderr
    (root / ".build-lock").mkdir()
    with pytest.raises(RuntimeError, match="install/build/prune is active"):
        prune_generations(root, offline=True)
    (root / ".build-lock").rmdir()
    preview = subprocess.run([*cmd, "--offline"], capture_output=True, text=True, check=True)
    assert "Would remove 1" in preview.stdout
    assert oldest.is_dir()
    result = subprocess.run([*cmd, "--offline", "--apply"], capture_output=True, text=True, check=True)
    assert "Removed 1" in result.stdout
    assert not oldest.exists()
    assert active_generation(root) == active
    assert newest.is_dir() and second_newest.is_dir() and flat_index.is_file() and unknown.is_dir()


def test_prune_does_not_touch_symlinks_or_trees_that_contain_them(tmp_path):
    root = tmp_path / "install"
    generations = root / GENERATIONS
    active, linked, containing_link = (generations / (char * 32) for char in "abc")
    active.mkdir(parents=True)
    containing_link.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    try:
        linked.symlink_to(outside, target_is_directory=True)
        (containing_link / "link").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("filesystem does not permit symlinks")
    (root / CURRENT).write_text(active.name + "\n", encoding="ascii")
    assert prune_generations(root, offline=True, keep=0, apply=True) == []
    assert linked.is_symlink() and (containing_link / "link").is_symlink() and outside.is_dir()
