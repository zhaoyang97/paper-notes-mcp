"""Build/pack contract for flagged release generations (not release approval)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from pathlib import Path

MANIFEST = "release-manifest.json"
INDEX_SUFFIXES = (".sqlite3", ".json.gz", ".json")
INDEX_NAMES = {f"bm25_notes_{lang}{suffix}" for lang in ("zh", "en") for suffix in INDEX_SUFFIXES}
OPTIONAL_FILES = {"papers_with_notes.jsonl", "topics.json"}
_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_SHA256 = re.compile(r"[0-9a-f]{64}")


def require_label(value: str, name: str) -> None:
    if not isinstance(value, str) or not _LABEL.fullmatch(value):
        raise ValueError(f"Invalid {name}: expected letters, digits, dots, underscores or hyphens")


def require_regular(path: Path) -> int:
    """Return file size without accepting symlinks, hardlinks or special files."""
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError(f"Expected a regular file without links: {path}")
    return info.st_size


def require_directory(path: Path) -> None:
    if path.is_symlink() or not path.is_dir():
        raise ValueError(f"Expected a real directory, not a symlink: {path}")


def sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def read_regular_bytes(path: Path) -> bytes:
    """Read the same regular, unlinked file that is hashed or parsed."""
    require_regular(path)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError(f"Expected a regular file without links: {path}")
        return stream.read()


def read_json(path: Path):
    def unique_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"Duplicate JSON key: {key}")
            obj[key] = value
        return obj

    return json.loads(read_regular_bytes(path).decode("utf-8"), object_pairs_hook=unique_keys)


def require_sha256(value: str) -> None:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise ValueError("Invalid SHA-256 digest")


def payload_paths(stage: Path) -> dict[str, Path]:
    """Enumerate exactly the permitted payload files, rejecting every unexpected entry."""
    require_directory(stage)
    paths: dict[str, Path] = {}

    def scan(directory: Path, depth: int) -> None:
        for child in sorted(directory.iterdir()):
            name = child.name
            if "\\" in name or ":" in name or name.startswith("."):
                raise ValueError(f"Unexpected release entry: {child}")
            if depth == 0 and name == MANIFEST:
                require_regular(child)
                continue
            if (depth == 0 and name in {"notes_zh", "notes_en"}) or depth in (1, 2):
                require_directory(child)
                if not any(child.iterdir()):
                    raise ValueError(f"Unexpected empty release directory: {child}")
                scan(child, depth + 1)
            elif (depth == 0 and name in INDEX_NAMES | OPTIONAL_FILES) or (
                depth == 3 and child.suffix == ".md"
            ):
                require_regular(child)
                paths[child.relative_to(stage).as_posix()] = child
            else:
                raise ValueError(f"Unexpected release entry: {child}")

    scan(stage, 0)
    for lang in ("zh", "en"):
        if sum(f"bm25_notes_{lang}{suffix}" in paths for suffix in INDEX_SUFFIXES) != 1:
            raise ValueError(f"Release generation needs exactly one {lang} index")
        if not any(name.startswith(f"notes_{lang}/") for name in paths):
            raise ValueError(f"Release generation needs a {lang} Markdown mirror")
    return paths


def write_manifest(stage: Path, source_version: str) -> None:
    require_label(source_version, "source version")
    payload = {
        "schema_version": 1,
        "mode": "release",
        "source_version": source_version,
        "files": {name: sha256_file(path) for name, path in payload_paths(stage).items()},
    }
    with (stage / MANIFEST).open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")


def load_manifest(stage: Path) -> tuple[dict[str, Path], dict[str, str]]:
    path = stage / MANIFEST
    if not path.exists() and not path.is_symlink():
        raise ValueError("Active corpus has no release build manifest")
    payload = read_json(path)
    if not isinstance(payload, dict) or set(payload) != {"schema_version", "mode", "source_version", "files"}:
        raise ValueError("Invalid release build manifest")
    if type(payload["schema_version"]) is not int or payload["schema_version"] != 1 or payload["mode"] != "release":
        raise ValueError("Unsupported release build manifest version or mode")
    require_label(payload["source_version"], "source version")
    paths = payload_paths(stage)
    hashes = payload["files"]
    if not isinstance(hashes, dict) or hashes.keys() != paths.keys():
        raise ValueError("Release build manifest does not match the payload file set")
    if any(not isinstance(digest, str) or not _SHA256.fullmatch(digest) for digest in hashes.values()):
        raise ValueError("Invalid SHA-256 in release build manifest")
    return paths, hashes
