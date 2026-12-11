"""Versioned BM25 storage. Only postings for queried terms are decoded."""

from __future__ import annotations

import json
import math
import sqlite3
import weakref
from collections.abc import Iterable, Mapping
from contextlib import closing
from pathlib import Path
from struct import Struct, iter_unpack
from threading import Lock

from ..vendored.search.indexer import IndexDocument
from .cjk_index import CJKSearchIndex

_VERSION = 1
_PAIR = Struct("<II")


def _validate_postings_row(
    term: str, df: int, pairs: Iterable[tuple[int, int]], documents: Mapping[int, IndexDocument],
) -> None:
    if not isinstance(term, str) or not term:
        raise ValueError(f"Invalid postings term: {term!r}")
    if type(df) is not int or not 1 <= df <= len(documents):
        raise ValueError(f"Invalid postings document frequency for {term!r}")
    seen: set[int] = set()
    for pair in pairs:
        if len(pair) != 2:
            raise ValueError(f"Invalid postings pair for {term!r}")
        doc_id, frequency = pair
        if type(doc_id) is not int or type(frequency) is not int:
            raise ValueError(f"Invalid postings pair for {term!r}")
        document = documents.get(doc_id)
        if document is None or doc_id in seen:
            raise ValueError(f"Invalid or duplicate postings reference {doc_id} for {term!r}")
        if not 0 < frequency <= document.doc_length:
            raise ValueError(f"Invalid postings term frequency for {term!r} in document {doc_id}")
        seen.add(doc_id)
    if len(seen) != df:
        raise ValueError(f"Invalid postings document frequency for {term!r}")


def validate_legacy_postings(index: CJKSearchIndex) -> None:
    """Apply the same checks to legacy JSON, which derives df from the posting list."""
    for term, pairs in index.inverted_index.items():
        _validate_postings_row(term, index.doc_freq[term], pairs, index.documents)


def write_index(
    index: CJKSearchIndex,
    path: Path,
    *,
    distinctions_by_filepath: dict[str, list[str]] | None = None,
) -> None:
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(f"PRAGMA user_version = {_VERSION}")
        db.executescript("""
            CREATE TABLE meta (total INTEGER, avg REAL, built_at TEXT);
            CREATE TABLE documents (
                id INTEGER PRIMARY KEY, filepath TEXT, title TEXT, venue TEXT,
                area TEXT, arxiv_id TEXT, summary TEXT, keywords TEXT, length INTEGER
            );
            CREATE TABLE postings (term TEXT PRIMARY KEY, df INTEGER, pairs BLOB)
                WITHOUT ROWID;
            CREATE TABLE distinctions (doc_id INTEGER PRIMARY KEY, labels TEXT)
                WITHOUT ROWID;
        """)
        db.execute("INSERT INTO meta VALUES (?, ?, ?)", (
            index.total_docs, index.avg_doc_length, index.info()["built_at"],
        ))
        db.executemany("INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (
            (d.doc_id, d.filepath, d.title, d.venue, d.area, d.arxiv_id, d.summary,
             json.dumps(d.keywords, ensure_ascii=False), d.doc_length)
            for d in index.documents.values()
        ))
        db.executemany("INSERT INTO postings VALUES (?, ?, ?)", (
            (term, len(pairs), b"".join(_PAIR.pack(*pair) for pair in pairs))
            for term, pairs in index.inverted_index.items()
        ))
        if distinctions_by_filepath:
            db.executemany("INSERT INTO distinctions VALUES (?, ?)", (
                (d.doc_id, json.dumps(labels, ensure_ascii=False))
                for d in index.documents.values()
                if (labels := distinctions_by_filepath.get(d.filepath))
            ))


class SQLiteSearchIndex(CJKSearchIndex):
    def __init__(self) -> None:
        super().__init__()
        self._db: sqlite3.Connection | None = None
        self._lock = Lock()
        self._close_db: weakref.finalize | None = None
        self.distinctions: dict[int, tuple[str, ...]] = {}

    def load(self, path: Path) -> int:
        if self._db is not None:
            raise RuntimeError("Load each SQLite snapshot into a new index instance")
        # Keep the same handle for metadata and postings. The builder replaces
        # the file rather than modifying it in place; in-flight queries keep
        # using their original snapshot even when the pathname is replaced.
        db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1",
                             uri=True, check_same_thread=False)
        try:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version != _VERSION:
                raise ValueError(f"Unsupported search index version {version}: {path}")
            self.total_docs, self.avg_doc_length, self._built_at = db.execute(
                "SELECT total, avg, built_at FROM meta"
            ).fetchone()
            self.documents = {
                row[0]: IndexDocument(
                    doc_id=row[0], filepath=row[1], title=row[2], venue=row[3],
                    area=row[4], arxiv_id=row[5], summary=row[6], keywords=json.loads(row[7]),
                    doc_length=row[8],
                )
                for row in db.execute("SELECT * FROM documents ORDER BY id")
            }
            has_dist = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='distinctions'"
            ).fetchone()
            if has_dist:
                self.distinctions = {
                    row[0]: tuple(json.loads(row[1]))
                    for row in db.execute("SELECT doc_id, labels FROM distinctions")
                }
            self._vocab_size = db.execute("SELECT count(*) FROM postings").fetchone()[0]
        except BaseException:
            db.close()
            raise
        self._db = db
        self._close_db = weakref.finalize(self, db.close)
        return self.total_docs

    def close(self) -> None:
        """Release the SQLite handle (needed before removing a rejected stage on Windows)."""
        with self._lock:
            if self._close_db is not None:
                self._close_db()
                self._close_db = None
                self._db = None

    def validate_postings(self) -> None:
        """Validate one SQLite row at a time; ordinary searches do not run this scan."""
        assert self._db is not None
        with self._lock:
            for term, df, pairs in self._db.execute("SELECT term, df, pairs FROM postings"):
                if not isinstance(pairs, bytes) or len(pairs) % _PAIR.size:
                    raise ValueError(f"Invalid postings BLOB for {term!r}")
                if type(df) is not int or df != len(pairs) // _PAIR.size:
                    raise ValueError(f"Invalid postings document frequency for {term!r}")
                _validate_postings_row(term, df, _PAIR.iter_unpack(pairs), self.documents)

    def _one(self, sql: str, term: str):
        assert self._db is not None
        with self._lock:
            return self._db.execute(sql, (term,)).fetchone()

    def info(self) -> dict:
        return {**super().info(), "vocab_size": self._vocab_size}

    def iter_query_postings(self, terms):
        for term in terms:
            row = self._one("SELECT df, pairs FROM postings WHERE term = ?", term)
            if row is not None:
                yield term, self._idf(row[0]), iter_unpack(_PAIR.format, row[1])

    def get_postings(self, term: str) -> list[tuple[int, int]]:
        row = self._one("SELECT pairs FROM postings WHERE term = ?", term)
        return list(iter_unpack(_PAIR.format, row[0])) if row else []

    def get_idf(self, term: str) -> float:
        row = self._one("SELECT df FROM postings WHERE term = ?", term)
        return self._idf(row[0]) if row else 0.0

    def _idf(self, df: int) -> float:
        return math.log((self.total_docs - df + 0.5) / (df + 0.5) + 1) if df else 0.0
