"""Resolve index paths against a local Markdown mirror."""

from __future__ import annotations

from pathlib import Path, PurePosixPath, PureWindowsPath


def local_note_file(mirror: Path, filepath: str) -> Path | None:
    """Return an existing Markdown file inside the resolved mirror, or None."""
    relative = PurePosixPath(filepath.replace("\\", "/"))
    if (relative.is_absolute() or PureWindowsPath(filepath).drive
            or ".." in relative.parts or relative.suffix != ".md"):
        return None
    try:
        note = (mirror / relative).resolve()
        if note.is_relative_to(mirror) and note.is_file():
            return note
    except (OSError, RuntimeError, ValueError):
        pass
    return None


def read_note_body(note: Path) -> str:
    """Read a nonblank UTF-8 note, or report why it cannot be read."""
    body = note.read_text(encoding="utf-8")
    if not body.lstrip("\ufeff").strip():
        raise ValueError("empty Markdown")
    return body


def verify_markdown(mirror: Path, paths) -> int:
    mirror = mirror.resolve()
    count = invalid = 0
    examples = []
    for filepath in paths:
        count += 1
        note = local_note_file(mirror, filepath)
        try:
            if note is None:
                raise ValueError("missing or invalid path")
            read_note_body(note)
        except (OSError, ValueError) as exc:
            invalid += 1
            if len(examples) < 3:
                reason = "invalid UTF-8" if isinstance(exc, UnicodeDecodeError) else str(exc)
                examples.append(f"{filepath}: {reason}")
    if invalid:
        raise ValueError(f"{invalid:,} indexed notes missing or invalid in {mirror} "
                         f"(e.g. {'; '.join(examples)})")
    return count
