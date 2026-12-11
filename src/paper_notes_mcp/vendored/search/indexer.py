"""倒排索引构建器：解析笔记文件，构建可搜索的倒排索引。"""

import json
import math
import re
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from ..config import DOCS_DIR
from ..parser import NoteMetadata, scan_all_notes, normalize_title


@dataclass
class IndexDocument:
    """索引中的一个文档。"""
    doc_id: int
    filepath: str
    title: str
    venue: str
    area: str
    arxiv_id: str
    summary: str
    keywords: list[str]
    term_freq: dict[str, int] = field(default_factory=dict)
    doc_length: int = 0


class SearchIndex:
    """倒排索引：支持构建、保存、加载、查询。

    索引结构:
        inverted_index: {term: [(doc_id, term_freq), ...]}
        documents: {doc_id: IndexDocument}
        doc_freq: {term: 出现该 term 的文档数}
    """

    def __init__(self):
        self.documents: dict[int, IndexDocument] = {}
        self.inverted_index: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self.doc_freq: dict[str, int] = defaultdict(int)
        self.total_docs: int = 0
        self.avg_doc_length: float = 0.0
        self._built_at: str = ""

    # ─── 文本分词 ───

    @staticmethod
    def tokenize(text: str) -> list[str]:
        """简单分词：小写化 + 按非字母数字拆分。

        对中英文混合文本进行基础的 unigram 分词。
        英文按空格和标点切分；中文按单字切分。
        """
        text = text.lower()
        # 去 LaTeX
        text = re.sub(r"\$[^$]*\$", " ", text)
        text = re.sub(r"\\[a-zA-Z]+\{[^}]*\}", " ", text)
        # 拆分中文字符
        text = re.sub(r"([\u4e00-\u9fff])", r" \1 ", text)
        # 按非字母数字下划线拆分
        tokens = re.findall(r"[a-z0-9\u4e00-\u9fff_]+", text)
        # 过滤太短的 token
        return [t for t in tokens if len(t) > 1 or "\u4e00" <= t <= "\u9fff"]

    # ─── 构建索引 ───

    def build(
        self,
        docs_dir: Path | None = None,
        venues: list[str] | None = None,
    ) -> int:
        """从笔记文件构建倒排索引。

        Args:
            docs_dir: 文档根目录
            venues: 限定会议

        Returns:
            索引文档数
        """
        notes = scan_all_notes(docs_dir or DOCS_DIR, venues=venues, include_stubs=False)
        return self._build_from_notes(notes)

    def _build_from_notes(self, notes: list[NoteMetadata]) -> int:
        """从笔记元数据列表构建索引。"""
        self.documents.clear()
        self.inverted_index.clear()
        self.doc_freq.clear()

        total_length = 0

        for doc_id, note in enumerate(notes):
            # 构建文档文本：标题(权重3) + 摘要(权重2) + 关键词(权重2) + 正文
            weighted_text = (
                (note.title + " ") * 3
                + (note.summary + " ") * 2
                + (" ".join(note.keywords) + " ") * 2
                + self._extract_body(note.content)
            )

            tokens = self.tokenize(weighted_text)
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
                term_freq=dict(term_freq),
                doc_length=len(tokens),
            )
            self.documents[doc_id] = doc
            total_length += len(tokens)

            # 更新倒排索引
            for term, freq in term_freq.items():
                self.inverted_index[term].append((doc_id, freq))

        # 计算文档频率
        for term, postings in self.inverted_index.items():
            self.doc_freq[term] = len(postings)

        self.total_docs = len(self.documents)
        self.avg_doc_length = total_length / self.total_docs if self.total_docs else 0
        self._built_at = time.strftime("%Y-%m-%d %H:%M:%S")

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

    # ─── 序列化 ───

    def save(self, path: Path) -> None:
        """将索引保存为 JSON。"""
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
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=1),
            encoding="utf-8",
        )

    def load(self, path: Path) -> int:
        """从 JSON 加载索引。返回文档数。"""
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

    # ─── 查询支持 ───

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
