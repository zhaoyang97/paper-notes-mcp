"""BM25 检索引擎：基于倒排索引的全文检索。"""

import math
from dataclasses import dataclass
from pathlib import Path

from .indexer import SearchIndex


@dataclass
class SearchResult:
    """单条检索结果。"""
    doc_id: int
    score: float
    title: str
    filepath: str
    venue: str
    area: str
    arxiv_id: str
    summary: str
    keywords: list[str]


class SearchEngine:
    """BM25 检索引擎。

    BM25 公式:
        score(D, Q) = Σ IDF(qi) · (f(qi, D) · (k1 + 1)) / (f(qi, D) + k1 · (1 - b + b · |D| / avgdl))

    其中:
        f(qi, D) = query term qi 在文档 D 中的词频
        |D| = 文档 D 的长度
        avgdl = 平均文档长度
        k1 = 词频饱和参数（默认 1.5）
        b = 文档长度归一化参数（默认 0.75）
    """

    DEFAULT_K1 = 1.5
    DEFAULT_B = 0.75

    def __init__(
        self,
        index: SearchIndex | None = None,
        k1: float = DEFAULT_K1,
        b: float = DEFAULT_B,
    ):
        self.index = index or SearchIndex()
        self.k1 = k1
        self.b = b

    def load_or_build(
        self,
        index_path: Path | None = None,
        docs_dir: Path | None = None,
        venues: list[str] | None = None,
    ) -> int:
        """加载索引文件，若不存在则构建并保存。"""
        if index_path and index_path.exists():
            return self.index.load(index_path)

        count = self.index.build(docs_dir=docs_dir, venues=venues)
        if index_path:
            self.index.save(index_path)
        return count

    # ─── BM25 核心 ───

    def _bm25_score(
        self,
        term: str,
        doc_id: int,
        term_freq: int,
    ) -> float:
        """计算单个 term 对单个文档的 BM25 分数。"""
        idf = self.index.get_idf(term)
        if idf <= 0:
            return 0.0

        doc = self.index.documents[doc_id]
        dl = doc.doc_length
        avgdl = self.index.avg_doc_length

        tf_component = (term_freq * (self.k1 + 1)) / (
            term_freq + self.k1 * (1 - self.b + self.b * dl / avgdl)
        )
        return idf * tf_component

    def search(
        self,
        query: str,
        top_k: int = 20,
        venue: str | None = None,
        area: str | None = None,
    ) -> list[SearchResult]:
        """执行 BM25 检索。

        Args:
            query: 搜索查询
            top_k: 返回前 K 条结果
            venue: 限定会议（区分大小写）
            area: 限定领域

        Returns:
            按分数降序排列的搜索结果列表
        """
        tokens = self.index.tokenize(query)
        if not tokens:
            return []

        # 计算每个文档的 BM25 累计分数
        scores: dict[int, float] = {}

        for token in tokens:
            postings = self.index.get_postings(token)
            for doc_id, tf in postings:
                score = self._bm25_score(token, doc_id, tf)
                scores[doc_id] = scores.get(doc_id, 0.0) + score

        if not scores:
            return []

        # 过滤条件
        if venue or area:
            filtered = {}
            for doc_id, score in scores.items():
                doc = self.index.documents[doc_id]
                if venue and doc.venue != venue:
                    continue
                if area and doc.area != area:
                    continue
                filtered[doc_id] = score
            scores = filtered

        # 排序取 top_k
        ranked = sorted(scores.items(), key=lambda x: -x[1])[:top_k]

        results = []
        for doc_id, score in ranked:
            doc = self.index.documents[doc_id]
            results.append(SearchResult(
                doc_id=doc_id,
                score=round(score, 4),
                title=doc.title,
                filepath=doc.filepath,
                venue=doc.venue,
                area=doc.area,
                arxiv_id=doc.arxiv_id,
                summary=doc.summary,
                keywords=doc.keywords,
            ))

        return results

    def search_by_title(
        self,
        title: str,
        top_k: int = 10,
    ) -> list[SearchResult]:
        """按标题精确搜索（利用标题加权）。"""
        return self.search(title, top_k=top_k)

    def search_by_keyword(
        self,
        keyword: str,
        venue: str | None = None,
        top_k: int = 50,
    ) -> list[SearchResult]:
        """按关键词搜索（可限定会议）。"""
        return self.search(keyword, top_k=top_k, venue=venue)

    def similar_notes(
        self,
        filepath: str,
        top_k: int = 10,
    ) -> list[SearchResult]:
        """查找与指定笔记相似的论文（基于标题 + 摘要）。"""
        # 找到目标文档
        target_doc = None
        for doc in self.index.documents.values():
            if doc.filepath == filepath:
                target_doc = doc
                break

        if not target_doc:
            return []

        query = target_doc.title + " " + target_doc.summary
        results = self.search(query, top_k=top_k + 1)

        # 排除自身
        return [r for r in results if r.filepath != filepath][:top_k]

    # ─── 统计 ───

    def index_info(self) -> dict:
        """返回引擎和索引的统计信息。"""
        info = self.index.info()
        info["bm25_k1"] = self.k1
        info["bm25_b"] = self.b
        return info
