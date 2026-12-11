"""Runtime registry: lazy-loads NoteService(s) and exposes them to tools.

Splits the "where does the data live" question out of every tool module.
Resolution order for the data dir:

1. ``$PAPER_NOTES_MCP_DATA_DIR`` environment variable (absolute path)
2. The per-user cache directory (``~/.cache/paper-notes-mcp/corpus`` on POSIX,
   ``%LOCALAPPDATA%/paper-notes-mcp/corpus`` on Windows) when populated
3. The source-checkout default ``src/paper_notes_mcp/data/`` directory
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache, wraps
from pathlib import Path

from .services.corpus_layout import active_generation, default_corpus_dir, has_corpus_data
from .services.note_service import NoteService
from .services.paper_list import PaperListService
from .services.topic_service import TopicService
from .vendored.config import data_dir as bundled_data_dir

_snapshot: ContextVar[Path | None] = ContextVar("corpus_snapshot", default=None)


def resolve_data_dir() -> Path:
    """Resolve the request's corpus generation, or the currently active one."""
    pinned = _snapshot.get()
    if pinned is not None:
        return pinned
    env = os.environ.get("PAPER_NOTES_MCP_DATA_DIR")
    if env:
        root = Path(env).expanduser().resolve()
    else:
        cached = default_corpus_dir()
        bundled = bundled_data_dir()
        if has_corpus_data(cached):
            root = cached
        elif has_corpus_data(bundled):
            root = bundled
        else:
            root = cached
    return active_generation(root)


@contextmanager
def corpus_snapshot():
    token = _snapshot.set(resolve_data_dir())
    try:
        yield
    finally:
        _snapshot.reset(token)


def with_corpus_snapshot(fn):
    @wraps(fn)
    def run(*args, **kwargs):
        with corpus_snapshot():
            return fn(*args, **kwargs)
    return run


def index_path(lang: str) -> Path:
    """Resolve the runtime index in SQLite, gzip, then legacy JSON order."""
    if lang not in {"zh", "en", "classic"}:
        raise ValueError(f"Unsupported corpus language: {lang!r}")
    data_dir = resolve_data_dir()
    if lang == "classic":
        stem = "bm25_classic.json"
    else:
        stem = f"bm25_notes_{lang}.json"
    for name in (stem.removesuffix(".json") + ".sqlite3", stem + ".gz", stem):
        candidate = data_dir / name
        if candidate.is_file():
            return candidate
    return data_dir / stem


def markdown_dir(lang: str) -> Path:
    """Path to the per-language markdown mirror under the data dir."""
    if lang == "classic":
        return resolve_data_dir() / "classic"
    return resolve_data_dir() / f"notes_{lang}"


def _file_revision(path: Path) -> tuple[int, int, int, int, int]:
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


@lru_cache(maxsize=4)
def _load_note_service(path: Path, lang: str, revision: tuple[int, ...]) -> NoteService:
    return NoteService.load(path, lang=lang)


def get_note_service(lang: str = "zh") -> NoteService:
    """Resolve the current snapshot; cache by language, path and file revision."""
    path = index_path(lang)
    try:
        revision = _file_revision(path)
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            f"BM25 index for lang={lang!r} not found at {path}. "
            "Run `papernotes-mcp --download-data` to fetch the prebuilt corpus, "
            "or set PAPER_NOTES_MCP_DATA_DIR to a local corpus directory."
        ) from exc
    return _load_note_service(path, lang, revision)


def get_note_service_with_fallback(lang: str = "zh") -> tuple[NoteService, str]:
    """Load ``NoteService`` for ``lang``, falling back between ``'zh'`` and ``'en'``.

    Returns ``(service, actual_lang)``. Re-raises ``FileNotFoundError`` only
    when neither the requested language nor its bilingual fallback exists.
    """
    try:
        return get_note_service(lang=lang), lang
    except FileNotFoundError:
        fallback = {"en": "zh", "zh": "en"}.get(lang)
        if fallback is not None:
            try:
                return get_note_service(lang=fallback), fallback
            except FileNotFoundError:
                pass
        raise


def reset_cache() -> None:
    """Drop cached service instances (used by tests)."""
    _load_note_service.cache_clear()
    _load_paper_list.cache_clear()
    _load_topic_service.cache_clear()


@lru_cache(maxsize=4)
def _load_paper_list(path: Path, revision: tuple[int, ...]) -> PaperListService:
    return PaperListService(path)


def get_paper_list() -> PaperListService:
    path = resolve_data_dir() / "papers_with_notes.jsonl"
    try:
        revision = _file_revision(path)
    except FileNotFoundError as exc:
        raise FileNotFoundError("Paper catalog unavailable. Build the corpus with --catalog-dir.") from exc
    return _load_paper_list(path, revision)


@lru_cache(maxsize=4)
def _load_topic_service(path: Path, revision: tuple[int, ...]) -> TopicService:
    return TopicService(path)


def get_topic_service() -> TopicService:
    path = resolve_data_dir() / "topics.json"
    try:
        revision = _file_revision(path)
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            "Curated topics catalog unavailable. Build the corpus with --topics-dir."
        ) from exc
    return _load_topic_service(path, revision)
