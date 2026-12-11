"""Resolve one immutable corpus generation, with support for flat legacy data."""

from __future__ import annotations

import os
import re
import shutil
import stat
import sys
from contextlib import contextmanager
from pathlib import Path

CURRENT = ".current"
GENERATIONS = ".generations"
BUILD_LOCK = ".build-lock"
_GENERATION_NAME = re.compile(r"[0-9a-f]{32}")


def bundled_data_dir() -> Path:
    """Locate optional local data in a source checkout."""
    return Path(__file__).resolve().parents[1] / "data"


def default_corpus_dir() -> Path:
    """Return the per-user cache directory for downloaded corpus data."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))
    return (base / "paper-notes-mcp" / "corpus").resolve()


def has_corpus_data(root: Path) -> bool:
    """Return True if ``root`` appears to hold a corpus generation or index."""
    if not root.is_dir():
        return False
    if (root / CURRENT).is_file():
        return True
    return any(
        (root / f"bm25_notes_{lang}{ext}").is_file()
        for lang in ("zh", "en")
        for ext in (".sqlite3", ".json.gz", ".json")
    )


def active_generation(root: Path) -> Path:
    pointer = root / CURRENT
    try:
        mode = pointer.lstat().st_mode
    except FileNotFoundError:
        return root
    if not stat.S_ISREG(mode):
        raise ValueError(f"Corpus generation pointer must be a regular file: {pointer}")
    with pointer.open(encoding="ascii") as stream:
        name = stream.read(34).strip()
        if stream.read(1) or not _GENERATION_NAME.fullmatch(name):
            raise ValueError(f"Invalid corpus generation pointer: {pointer}")
    path = root / GENERATIONS / name
    if path.is_symlink() or (root / GENERATIONS).is_symlink():
        raise ValueError(f"Corpus generation must be a real directory: {path}")
    if not path.is_dir():
        raise FileNotFoundError(f"Active corpus generation is missing: {path}")
    return path


@contextmanager
def corpus_build_lock(root: Path):
    """Share the existing writer lock with downloads and offline maintenance."""
    lock = root / BUILD_LOCK
    try:
        lock.mkdir()
    except FileExistsError as exc:
        raise RuntimeError(f"Another corpus install/build/prune is active (or left its lock): {lock}") from exc
    try:
        yield lock
    finally:
        shutil.rmtree(lock)


def _contains_link(path: Path) -> bool:
    """Do not prune trees with symlinks or Windows reparse points, even nested ones."""
    info = path.lstat()
    if (stat.S_ISLNK(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        return True
    return stat.S_ISDIR(info.st_mode) and any(_contains_link(child) for child in path.iterdir())


def prune_generations(
    root: Path, *, offline: bool = False, keep: int = 2, apply: bool = False,
) -> list[Path]:
    """After all readers/packers stop, keep current plus the newest inactive generations."""
    if not offline:
        raise ValueError("Stop all MCP servers and corpus packaging tasks, then confirm offline pruning")
    if type(keep) is not int or keep < 0:
        raise ValueError("The number of inactive generations to keep must be non-negative")
    root = root.expanduser()
    if root.is_symlink():
        raise ValueError(f"Refusing to prune through a symlink: {root}")
    root = root.resolve()
    if not root.is_dir():
        return []
    with corpus_build_lock(root):
        generations = root / GENERATIONS
        if (root / CURRENT).is_symlink() or generations.is_symlink() or generations.resolve() != generations:
            raise ValueError("Refusing to prune through a symlinked corpus pointer or generation store")
        current = active_generation(root)
        if current == root or not generations.is_dir():
            return []  # No active managed generation; do not touch flat or ambiguous data.
        candidates = sorted(
            (child for child in generations.iterdir()
             if child != current and _GENERATION_NAME.fullmatch(child.name)
             and not child.is_symlink() and child.is_dir()
             and child.resolve() == child),
            key=lambda child: (child.stat().st_mtime_ns, child.name),
            reverse=True,
        )
        removable = [child for child in candidates[keep:] if not _contains_link(child)]
        if apply:
            for child in removable:
                shutil.rmtree(child)
        return removable
