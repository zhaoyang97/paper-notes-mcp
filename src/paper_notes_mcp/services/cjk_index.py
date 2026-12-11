"""CJK-aware BM25 index: a thin subclass of the vendored :class:`SearchIndex`
that adds Chinese bigram tokens *without* editing the byte-frozen vendored
files (see ``vendored/README.md`` — the exact-copy contract).

Why bigrams
-----------
The upstream tokenizer splits CJK text into **single characters**. On a BM25
unigram model, a Chinese concept query like ``"即插即用"`` degrades into the
four high-frequency characters 即/插/即/用, which match almost everything and
rank nothing well. Adding adjacent-character **bigrams** (即插 / 插即 / 即用)
restores most of the lost phrase signal — this is the standard cheap fix for
CJK BM25.

Scope = header only
-------------------
Bigrams are added **only** to the high-value header fields (title, summary,
keywords), never to the note body. The body is long (~3.5k tokens/doc), so
bigramming it would multiply the shipped index size for marginal recall gain.
Header-scoped bigrams keep the size delta to a few percent while capturing the
fields agents actually query against.

Both index-build and query tokenization must agree, so:

* :meth:`tokenize` (used by the engine at *query* time) emits unigrams + CJK
  bigrams for the whole query string.
* :meth:`_build_from_notes` (used at *index* time) emits bigrams for the header
  fields and plain unigrams for the body.
"""

from __future__ import annotations

import gzip
import json
import time
from collections import defaultdict
from pathlib import Path

from ..vendored.search import SearchIndex
from ..vendored.search.indexer import IndexDocument


def _is_single_cjk(token: str) -> bool:
    return len(token) == 1 and "\u4e00" <= token <= "\u9fff"


def cjk_bigrams(unigrams: list[str]) -> list[str]:
    """Return adjacent-CJK-character bigrams from a unigram token list.

    The vendored tokenizer already isolates each CJK character as its own
    token, so two consecutive single-CJK tokens correspond to two adjacent
    characters in the source text. English tokens break adjacency (correctly).
    """
    out: list[str] = []
    for i in range(len(unigrams) - 1):
        a, b = unigrams[i], unigrams[i + 1]
        if _is_single_cjk(a) and _is_single_cjk(b):
            out.append(a + b)
    return out


def tokenize_cjk(text: str) -> list[str]:
    """Vendored unigram tokenization + appended CJK bigrams."""
    base = SearchIndex.tokenize(text)
    return base + cjk_bigrams(base)


#: Lightweight bilingual query-expansion table for common AI concepts whose
#: Chinese phrasing rarely appears verbatim in English-keyworded notes.
_BILINGUAL_SYNONYMS: tuple[tuple[str, str], ...] = (
    ("即插即用", "plug and play"),
    ("零样本", "zero shot"),
    ("少样本", "few shot"),
    ("思维链", "chain of thought"),
    ("强化学习", "reinforcement learning"),
    ("对比学习", "contrastive learning"),
    ("自监督", "self supervised"),
    ("知识蒸馏", "knowledge distillation"),
    ("模型压缩", "model compression"),
    ("量化", "quantization"),
    ("剪枝", "pruning"),
    ("扩散模型", "diffusion model"),
    ("多模态", "multimodal"),
    ("检索增强", "retrieval augmented"),
    ("具身智能", "embodied"),
    ("世界模型", "world model"),
    ("自动驾驶", "autonomous driving"),
    ("目标检测", "object detection"),
    ("语义分割", "semantic segmentation"),
    ("图像恢复", "image restoration"),
    ("长上下文", "long context"),
    ("幻觉", "hallucination"),
    ("微调", "fine tuning"),
    ("对齐", "alignment"),
    ("越狱", "jailbreak"),
    ("推理加速", "inference acceleration"),
    ("稀疏注意力", "sparse attention"),
    ("测试时", "test time"),
)


def expand_bilingual_query(query: str) -> str:
    """Append bilingual counterpart terms when a known AI concept appears.

    Only adds the counterpart that is not already present in ``query`` so
    mixed-language queries don't get double-weighted.
    """
    if not query:
        return query
    q_lower = query.lower()
    extras: list[str] = []
    for zh, en in _BILINGUAL_SYNONYMS:
        has_zh = zh in query
        has_en = en in q_lower or en.replace(" ", "-") in q_lower
        if has_zh and not has_en:
            extras.append(en)
        elif has_en and not has_zh:
            extras.append(zh)
    if not extras:
        return query
    return query + " " + " ".join(extras)


class CJKSearchIndex(SearchIndex):
    """``SearchIndex`` whose tokenization is CJK-bigram aware.

    Loading a plain (unigram-built) index into this class is safe: bigram
    query tokens simply find no postings, and the unigram subset still
    matches — so the change is backward compatible.
    """

    @staticmethod
    def tokenize(text: str) -> list[str]:  # noqa: D102 - see module docstring
        return tokenize_cjk(text)

    def _build_from_notes(self, notes) -> int:
        """Mirror of ``SearchIndex._build_from_notes`` with header-scoped CJK
        bigrams. Body tokens stay unigram to bound index size.
        """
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

            tokens = tokenize_cjk(header_text) + SearchIndex.tokenize(body_text)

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

        Drops ``indent=1`` from the vendored writer, cutting uncompressed JSON
        size significantly, and supports transparent ``.json.gz`` output.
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
