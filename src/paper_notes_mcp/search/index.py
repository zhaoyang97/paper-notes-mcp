"""In-memory BM25 postings and JSON/gzip index persistence."""

from __future__ import annotations

import gzip
import json
import math
import time
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .tokenizer import tokenize_cjk, tokenize_unigrams


@dataclass
class IndexDocument:
    """Metadata for one indexed note."""
    doc_id: int
    filepath: str
    title: str
    venue: str
    area: str
    arxiv_id: str
    summary: str
    keywords: list[str]
    doc_length: int = 0


class IndexableNote(Protocol):
    rel_path: str
    title: str
    conference: str
    area_from_path: str
    arxiv_id: str
    summary: str
    keywords: list[str]
    content: str


class SearchIndex:
    """Index Chinese bigrams only for high-value header fields."""

    tokenize = staticmethod(tokenize_cjk)

    def __init__(self) -> None:
        self.documents: dict[int, IndexDocument] = {}
        self.inverted_index: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self.doc_freq: dict[str, int] = defaultdict(int)
        self.total_docs: int = 0
        self.avg_doc_length: float = 0.0
        self._built_at: str = ""

    def build_from_notes(self, notes: Iterable[IndexableNote]) -> int:
        """Build postings with title, summary, and keyword boosts and unigram-only body tokens."""
        self.documents.clear()
        self.inverted_index.clear()
        self.doc_freq.clear()

        total_length = 0

        for doc_id, note in enumerate(notes):
            # Header (bigram-enriched): title ×3 + summary ×2 + keywords ×2.
            header_text = (
                (note.title + " ") * 3
                + (note.summary + " ") * 2
                + (" ".join(note.keywords) + " ") * 2
            )
            body_text = self._extract_body(note.content)

            tokens = tokenize_cjk(header_text) + tokenize_unigrams(body_text)

            term_freq: dict[str, int] = defaultdict(int)
            for token in tokens:
                term_freq[token] += 1

            doc = IndexDocument(
                doc_id=doc_id,
                filepath=note.rel_path,
                title=note.title,
                venue=note.conference,
                area=note.area_from_path,
                arxiv_id=note.arxiv_id,
                summary=note.summary,
                keywords=note.keywords,
                doc_length=len(tokens),
            )
            self.documents[doc_id] = doc
            total_length += len(tokens)

            for term, freq in term_freq.items():
                self.inverted_index[term].append((doc_id, freq))

        for term, postings in self.inverted_index.items():
            self.doc_freq[term] = len(postings)

        self.total_docs = len(self.documents)
        self.avg_doc_length = total_length / self.total_docs if self.total_docs else 0
        self._built_at = time.strftime("%Y-%m-%d %H:%M:%S")

        return self.total_docs

    def save(self, path: Path) -> None:
        """Save index as compact JSON (or gzip-compressed JSON when ``*.gz``).

        """
        data = {
            "meta": {
                "total_docs": self.total_docs,
                "avg_doc_length": self.avg_doc_length,
                "vocab_size": len(self.inverted_index),
                "built_at": self._built_at,
            },
            "documents": {
                str(doc_id): {
                    "filepath": doc.filepath,
                    "title": doc.title,
                    "venue": doc.venue,
                    "area": doc.area,
                    "arxiv_id": doc.arxiv_id,
                    "summary": doc.summary,
                    "keywords": doc.keywords,
                    "doc_length": doc.doc_length,
                }
                for doc_id, doc in self.documents.items()
            },
            "inverted_index": {
                term: postings
                for term, postings in self.inverted_index.items()
            },
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        stream = (gzip.open(path, "wt", encoding="utf-8", compresslevel=6)
                  if path.suffix == ".gz" else path.open("w", encoding="utf-8"))
        with stream:
            json.dump(data, stream, ensure_ascii=False, separators=(",", ":"))

    def load(self, path: Path) -> int:
        """Load index from plain ``.json`` or gzip-compressed ``.json.gz``."""
        if path.suffix == ".gz":
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                data = json.load(fh)
        else:
            data = json.loads(path.read_text(encoding="utf-8"))

        meta = data["meta"]
        self.total_docs = meta["total_docs"]
        self.avg_doc_length = meta["avg_doc_length"]
        self._built_at = meta.get("built_at", "")

        self.documents.clear()
        for doc_id_str, doc_dict in data["documents"].items():
            doc_id = int(doc_id_str)
            self.documents[doc_id] = IndexDocument(
                doc_id=doc_id,
                filepath=doc_dict["filepath"],
                title=doc_dict["title"],
                venue=doc_dict["venue"],
                area=doc_dict["area"],
                arxiv_id=doc_dict["arxiv_id"],
                summary=doc_dict["summary"],
                keywords=doc_dict.get("keywords", []),
                doc_length=doc_dict["doc_length"],
            )

        self.inverted_index.clear()
        self.doc_freq.clear()
        for term, postings in data["inverted_index"].items():
            self.inverted_index[term] = [tuple(p) for p in postings]
            self.doc_freq[term] = len(postings)

        return self.total_docs

    @staticmethod
    def _extract_body(content: str) -> str:
        """从笔记内容中提取正文（去掉元数据头部）。"""
        lines = content.split("\n")
        body_start = 0
        for i, line in enumerate(lines):
            if line.startswith("## "):
                body_start = i
                break
        return "\n".join(lines[body_start:])

    def get_postings(self, term: str) -> list[tuple[int, int]]:
        """获取某个 term 的倒排列表 [(doc_id, term_freq), ...]。"""
        return self.inverted_index.get(term, [])

    def get_idf(self, term: str) -> float:
        """计算 term 的 IDF 值。"""
        df = self.doc_freq.get(term, 0)
        if df == 0:
            return 0.0
        return math.log((self.total_docs - df + 0.5) / (df + 0.5) + 1.0)

    def info(self) -> dict:
        """返回索引统计信息。"""
        return {
            "total_docs": self.total_docs,
            "vocab_size": len(self.inverted_index),
            "avg_doc_length": round(self.avg_doc_length, 1),
            "built_at": self._built_at,
        }
