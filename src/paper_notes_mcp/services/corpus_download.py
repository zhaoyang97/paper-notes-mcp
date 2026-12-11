"""Download and atomically install a prebuilt corpus archive from GitHub Releases."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tarfile
import tempfile
import urllib.error
import urllib.request
from pathlib import Path, PurePosixPath, PureWindowsPath
from sqlite3 import DatabaseError
from typing import Any
from urllib.parse import unquote, urlsplit
from uuid import uuid4

from .. import __version__
from .corpus_layout import CURRENT, GENERATIONS, active_generation, corpus_build_lock
from .corpus_validation import validate_corpus

DEFAULT_CORPUS_REPO = "zhaoyang97/paper-notes-mcp"
DEFAULT_ASSET_PREFIX = "paper-notes-corpus"
_USER_AGENT = f"paper-notes-mcp/{__version__}"
_TAG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_SHA256 = re.compile(r"[a-fA-F0-9]{64}")
_ARCHIVE_DIGEST = ".archive-sha256"
_MAX_SIDECAR_SIZE = 64 * 1024


def _request_headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": _USER_AGENT,
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _fetch_json(url: str, *, timeout: float = 30.0) -> Any:
    req = urllib.request.Request(url, headers=_request_headers())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"GitHub API request failed ({exc.code}) for {url}: {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error requesting {url}: {exc.reason}") from exc


def _pick_corpus_assets(release: dict[str, Any], tag: str) -> tuple[str, str, str]:
    """Find the exact tag-bound archive and checksum pair, never a generic tarball."""
    if not _TAG.fullmatch(tag):
        raise ValueError(f"Invalid corpus release tag: {tag!r}")
    assets = release.get("assets") or []
    archive_name = f"{DEFAULT_ASSET_PREFIX}-{tag}.tar.gz"

    def asset_url(name: str) -> str:
        matches = [asset.get("browser_download_url") for asset in assets if asset.get("name") == name]
        if len(matches) > 1:
            raise ValueError(f"Release {tag!r} has duplicate asset {name}")
        if not matches or not isinstance(matches[0], str) or not matches[0]:
            raise FileNotFoundError(f"Release {tag!r} is missing the required asset {name}")
        return matches[0]

    return archive_name, asset_url(archive_name), asset_url(f"{archive_name}.sha256")


def resolve_release_asset(
    repo: str = DEFAULT_CORPUS_REPO,
    tag: str | None = None,
) -> tuple[str, str, str, str]:
    """Return ``(release_tag, archive_name, archive_url, sha256_url)``."""
    if tag is not None:
        if not _TAG.fullmatch(tag):
            raise ValueError(f"Invalid corpus release tag: {tag!r}")
        release = _fetch_json(f"https://api.github.com/repos/{repo}/releases/tags/{tag}")
        if release.get("tag_name") != tag or release.get("draft"):
            raise ValueError(f"Expected a published GitHub Release for {tag!r}")
        return (tag, *_pick_corpus_assets(release, tag))

    releases = _fetch_json(f"https://api.github.com/repos/{repo}/releases?per_page=20")
    if not isinstance(releases, list):
        raise RuntimeError(f"Unexpected GitHub releases response for {repo}")
    for release in releases:
        if release.get("draft") or release.get("prerelease"):
            continue
        candidate = release.get("tag_name")
        if not isinstance(candidate, str) or not _TAG.fullmatch(candidate):
            continue
        try:
            return (candidate, *_pick_corpus_assets(release, candidate))
        except FileNotFoundError:
            continue
    raise FileNotFoundError(
        f"No published corpus archive with a checksum found in GitHub Releases for {repo}. "
        "Pass --corpus-url with --corpus-sha256 or build a local corpus with scripts/build_index.py."
    )


def _normalize_sha256(digest: str) -> str:
    if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
        raise ValueError("Invalid SHA-256 digest: expected exactly 64 hexadecimal characters")
    return digest.lower()


def _parse_sha256_text(text: str, filename: str) -> str:
    matches = []
    for line in text.splitlines():
        parts = line.split(maxsplit=1)
        if len(parts) == 2 and parts[1].removeprefix("*") == filename:
            matches.append(_normalize_sha256(parts[0]))
    if len(matches) != 1:
        raise ValueError(f"Checksum sidecar must contain exactly one SHA-256 digest for {filename}")
    return matches[0]


def _release_sha256(url: str, filename: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(req, timeout=30.0) as response:
        content = response.read(_MAX_SIDECAR_SIZE + 1)
    if len(content) > _MAX_SIDECAR_SIZE:
        raise ValueError("SHA-256 sidecar is too large")
    return _parse_sha256_text(content.decode("utf-8"), filename)


def _download_file(url: str, dest: Path, *, timeout: float = 300.0) -> str:
    """Stream ``url`` to ``dest`` and return its SHA-256 hex digest."""
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    hasher = hashlib.sha256()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp, dest.open("wb") as out:
            while True:
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                hasher.update(chunk)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Download failed ({exc.code}) for {url}: {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error downloading {url}: {exc.reason}") from exc
    return hasher.hexdigest()


def _safe_extract_tar(archive: Path, dest: Path) -> None:
    """Extract regular files and directories only, below the fresh stage."""
    dest_resolved = dest.resolve()
    with tarfile.open(archive, "r:gz") as tf:
        members = []
        for member in tf:
            if not (member.isfile() or member.isdir()):
                raise ValueError(f"Refusing unsafe tar member: {member.name}")
            path = PurePosixPath(member.name)
            if (path.is_absolute() or ".." in path.parts or "\\" in member.name
                    or any(":" in part for part in path.parts)
                    or (os.name == "nt" and any(
                        part.endswith((".", " ")) or PureWindowsPath(part).is_reserved()
                        for part in path.parts
                    ))):
                raise ValueError(f"Refusing path traversal in tar member: {member.name}")
            if path.parts:
                members.append((member, path.parts))

        # Support archives with a single enclosing directory as well as a flat layout.
        roots = {parts[0] for _, parts in members}
        anchored = {f"bm25_notes_{lang}{ext}" for lang in ("zh", "en")
                    for ext in (".sqlite3", ".json.gz", ".json")}
        wrapped = len(roots) == 1 and any(len(parts) == 2 and parts[1] in anchored
                                          for _, parts in members)
        for member, parts in members:
            if wrapped:
                parts = parts[1:]
            if not parts:
                continue
            if parts[0] == _ARCHIVE_DIGEST:
                raise ValueError(f"Refusing reserved tar member: {member.name}")
            target = (dest_resolved / Path(*parts)).resolve()
            if not target.is_relative_to(dest_resolved):
                raise ValueError(f"Refusing path outside target directory: {member.name}")
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                extracted = tf.extractfile(member)
                if extracted is None:
                    raise ValueError(f"Could not read tar member: {member.name}")
                with extracted, target.open("xb") as out:
                    shutil.copyfileobj(extracted, out)


def _already_installed(
    active: Path | None, generations: Path, expected: str,
) -> tuple[Path, list[str]] | None:
    # An existing older generation can safely be reactivated after validation too.
    candidates = [active] if active is not None else []
    if generations.is_dir():
        candidates.extend(path for path in generations.iterdir()
                          if path != active and re.fullmatch(r"[0-9a-f]{32}", path.name))
    for path in candidates:
        if path.is_symlink() or not path.is_dir() or path.resolve() != path:
            continue
        marker = path / _ARCHIVE_DIGEST
        if marker.is_symlink() or not marker.is_file():
            continue
        try:
            with marker.open(encoding="ascii") as stream:
                if stream.read(66) != expected + "\n":
                    continue
            return path, validate_corpus(path)
        except (OSError, ValueError, DatabaseError, KeyError, TypeError, EOFError):
            continue  # Matching metadata is not evidence that the files remain healthy.
    return None


def _activate(root: Path, pointer: Path, name: str) -> None:
    with pointer.open("w", encoding="ascii") as stream:
        stream.write(name + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    pointer.replace(root / CURRENT)


def download_corpus(
    target_dir: Path,
    *,
    repo: str = DEFAULT_CORPUS_REPO,
    tag: str | None = None,
    url: str | None = None,
    expected_sha256: str | None = None,
) -> dict[str, Any]:
    """Download, verify, and atomically activate a corpus generation in ``target_dir``."""
    expected = _normalize_sha256(expected_sha256) if expected_sha256 is not None else None
    if url is None:
        release_tag, archive_name, url, sha_url = resolve_release_asset(repo=repo, tag=tag)
        sidecar_digest = _release_sha256(sha_url, archive_name)
        if expected is not None and expected != sidecar_digest:
            raise ValueError(f"SHA-256 mismatch between the explicit digest and sidecar for {archive_name}")
        expected = sidecar_digest
    else:
        if expected is None:
            raise ValueError("Direct corpus URLs require --corpus-sha256")
        release_tag = ""
        archive_name = unquote(PurePosixPath(urlsplit(url).path).name) or "corpus.tar.gz"

    target_dir = target_dir.expanduser().resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    with corpus_build_lock(target_dir) as lock:
        generations = target_dir / GENERATIONS
        if generations.is_symlink() or generations.resolve() != generations:
            raise ValueError(f"Corpus generation directory must not be a symlink: {generations}")
        pointer = lock / "next"
        try:
            active = active_generation(target_dir)
        except (OSError, ValueError):
            active = target_dir
        existing = _already_installed(active if active != target_dir else None, generations, expected)
        if existing is not None:
            stage, verified = existing
            if active != stage:
                _activate(target_dir, pointer, stage.name)
        else:
            stage = generations / uuid4().hex
            created = published = False
            try:
                with tempfile.TemporaryDirectory(prefix="paper-notes-dl-") as tmp:
                    archive_path = Path(tmp) / "corpus.tar.gz"
                    actual = _download_file(url, archive_path)
                    if actual != expected:
                        raise ValueError(
                            f"SHA-256 mismatch for {archive_name}: expected {expected}, got {actual}"
                        )
                    stage.mkdir(parents=True)
                    created = True
                    _safe_extract_tar(archive_path, stage)
                verified = validate_corpus(stage)
                with (stage / _ARCHIVE_DIGEST).open("x", encoding="ascii") as stream:
                    stream.write(expected + "\n")
                _activate(target_dir, pointer, stage.name)
                published = True
            finally:
                if created and not published:
                    shutil.rmtree(stage)
        return {
            "target_dir": str(target_dir),
            "generation": stage.name,
            "release_tag": release_tag,
            "archive_name": archive_name,
            "sha256": expected,
            "verified": verified,
            "reused": existing is not None,
        }
