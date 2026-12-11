"""Note service: thin wrapper around the vendored BM25 engine plus an improved
``find_similar`` algorithm (weighted query + keyword-Jaccard rerank +
area/venue boost + MMR diversification).

Everything here is host-agnostic — the MCP tool layer just adapts these
return types into TypedDicts.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from heapq import nlargest
from pathlib import Path

from ..vendored.search import SearchEngine, SearchIndex
from ..vendored.search.engine import SearchResult
from ..vendored.search.indexer import IndexDocument
from .cjk_index import CJKSearchIndex, expand_bilingual_query
from .facets import (
    distinction_matches,
    distinction_rank,
    keywords_match,
    split_venue,
    venue_matches,
    year_matches,
)
from .source_url import url_from_filepath
from .sqlite_index import SQLiteSearchIndex

# ─── find_similar v2 tunables (overridable in tests / future grid search) ───

#: Weight applied to ``Jaccard(target.keywords, candidate.keywords)`` when
#: blending it into the BM25 score. The actual blend uses the batch's
#: top BM25 score as a scaling unit so the Jaccard term can promote ~1 rank.
KEYWORD_BOOST_ALPHA: float = 1.0

#: Multiplicative boost applied when the candidate shares the source paper's
#: subfield (area).
SAME_AREA_BOOST: float = 0.30

#: Multiplicative boost applied when the candidate shares the source paper's
#: conference (venue).
SAME_VENUE_BOOST: float = 0.10

#: MMR trade-off: 1.0 = pure relevance, 0.0 = pure diversity.
MMR_LAMBDA: float = 0.70

#: Cap on the number of BM25 candidates we consider before re-ranking.
RERANK_POOL: int = 200

#: Cap on query length (unique tokens) — past ~60, BM25 noise dominates.
QUERY_TOKEN_CAP: int = 60

#: Stopwords stripped from the find_similar query (cheap; not used in indexing).
_STOPWORDS_EN: frozenset[str] = frozenset(
    """
    a an the and or but if while of in on at to from for by with without into onto
    is are was were be been being am do does did doing have has had having this that
    these those it its as so such not no nor only own same than then there here when
    where why how what which who whom whose all any both each few more most other
    some about above below between under over against during before after above
    via using paper papers our we propose proposed method model results show
    """.split()
)

_STOPWORDS_ZH: frozenset[str] = frozenset(
    "的 了 是 在 和 与 对 为 等 一 个 本 我 们 也 都 而 又 但 或 及 以 上 下 中 这 那 之 其 所 被 由".split()
)

#: Trailing version suffix on an arxiv id, e.g. the ``v2`` in ``2503.12345v2``.
_ARXIV_VERSION_RE = re.compile(r"v\d+$", re.IGNORECASE)


def normalize_arxiv_id(arxiv_id: str) -> str:
    """Normalise common arxiv-id spellings to the index's bare ``NNNN.NNNNN`` form.

    Strips surrounding whitespace, a leading ``arxiv:`` / ``arXiv:`` prefix and a
    trailing version suffix (``v1`` / ``v2`` / ...), so ``"arXiv:2503.12345v2"``
    and ``" 2503.12345 "`` both resolve to ``"2503.12345"``.
    """
    s = arxiv_id.strip()
    if ":" in s:
        prefix, _, rest = s.partition(":")
        if prefix.strip().lower() == "arxiv":
            s = rest.strip()
    return _ARXIV_VERSION_RE.sub("", s)


# ─── Result types ───


@dataclass(frozen=True)
class NoteHit:
    """A single search / similarity result, lang-agnostic.

    The MCP tool layer wraps this into a TypedDict with ``source_url``
    promoted to ``Required[str]`` for the schema-layer SEO signal.
    """

    title: str
    arxiv_id: str
    venue: str
    area: str
    venue_series: str
    year: int | None
    summary: str
    score: float
    filepath: str
    keywords: tuple[str, ...]
    source_url: str
    distinctions: tuple[str, ...] = ()
    language_actual: str = "zh"
    confidence: str = "manual_curated"


# ─── Service ───


class NoteService:
    """Search + similarity over a single pre-built BM25 index.

    One instance per language (``zh`` / ``en`` / ``classic``). The MCP server
    typically holds one or two of these in memory for the process lifetime.
    """

    def __init__(self, engine: SearchEngine, lang: str = "zh") -> None:
        self.engine = engine
        self.lang = lang
        # Lazily-built O(1) lookup maps over the (immutable) index documents,
        # so get_note / find_similar don't linear-scan the whole corpus per call.
        self._lookup: tuple[dict[str, IndexDocument], dict[str, IndexDocument],
                            dict[tuple[str, str], tuple[str, ...]]] | None = None

    # ── Construction helpers ──

    @classmethod
    def load(cls, index_path: Path, lang: str = "zh") -> NoteService:
        # CJKSearchIndex (not the vendored SearchIndex) so query-time
        # tokenization is bigram-aware, matching the bigram-enriched index.
        idx = SQLiteSearchIndex() if index_path.suffix == ".sqlite3" else CJKSearchIndex()
        idx.load(index_path)
        eng = SearchEngine(index=idx)
        return cls(eng, lang=lang)

    @classmethod
    def from_index(cls, index: SearchIndex, lang: str = "zh") -> NoteService:
        return cls(SearchEngine(index=index), lang=lang)

    # ── search ──

    def _bm25_scores(self, query: str) -> dict[int, float]:
        """Compute BM25 scores over the full index with pre-computed IDFs."""
        tokens = self.engine.index.tokenize(query)
        if not tokens:
            return {}
        token_weights: dict[str, float] = {}
        for tok in tokens:
            token_weights[tok] = token_weights.get(tok, 0.0) + 1.0
        return self._bm25_scores_for_weights(token_weights)

    def _bm25_scores_for_weights(self, token_weights: dict[str, float]) -> dict[int, float]:
        """Compute BM25 scores directly from a pre-weighted token dictionary."""
        if not token_weights:
            return {}
        idx = self.engine.index
        avgdl = idx.avg_doc_length
        if avgdl <= 0:
            return {}

        k1 = self.engine.k1
        b = self.engine.b
        k1_plus_1 = k1 + 1.0
        one_minus_b = 1.0 - b
        b_over_avgdl = b / avgdl
        docs = idx.documents
        scores: dict[int, float] = {}

        if isinstance(idx, SQLiteSearchIndex):
            query_postings = idx.iter_query_postings(token_weights)
        else:
            query_postings = ((tok, idx.get_idf(tok), idx.get_postings(tok))
                              for tok in token_weights)
        for tok, idf, postings in query_postings:
            if idf <= 0.0:
                continue
            weighted_idf = idf * token_weights[tok]
            for doc_id, tf in postings:
                doc = docs[doc_id]
                denom = tf + k1 * (one_minus_b + b_over_avgdl * doc.doc_length)
                scores[doc_id] = scores.get(doc_id, 0.0) + weighted_idf * (
                    tf * k1_plus_1 / denom
                )
        return scores

    def search(
        self,
        query: str,
        *,
        venue: str | None = None,
        area: str | None = None,
        year: int | None = None,
        year_min: int | None = None,
        year_max: int | None = None,
        keywords_any: list[str] | None = None,
        keywords_all: list[str] | None = None,
        distinction: str | None = None,
        top_k: int = 20,
    ) -> list[NoteHit]:
        """BM25 search with optional facet filters.

        ``venue`` accepts either a full fused venue (``"CVPR2025"``) or a
        conference series only (``"CVPR"`` matches every year). ``year`` /
        ``year_min`` / ``year_max`` filter on the year parsed from the venue.
        ``keywords_any`` / ``keywords_all`` filter on the human-curated
        keyword tags (case-insensitive substring match).

        Facets are applied to every scored document before selecting top_k,
        preserving BM25 rank order within the filtered set.
        """
        # Normalise empty strings / empty lists to None so a caller passing
        # ``keywords_any=[]`` or ``venue=""`` doesn't trip the deepened-pool
        # path for a filter that matches everything anyway.
        venue = venue.strip() if venue and venue.strip() else None
        area = area.strip() if area and area.strip() else None
        keywords_any = keywords_any or None
        keywords_all = keywords_all or None
        distinction = distinction.strip() if distinction and distinction.strip() else None
        if distinction and distinction.lower() == "all":
            distinction = None

        docs = self.engine.index.documents
        area_norm = area.strip().lower() if area else None
        query_clean = query.strip() if query else ""

        def _matches_facets(doc: IndexDocument) -> bool:
            if venue and not venue_matches(doc.venue, venue):
                return False
            if area_norm and doc.area.lower() != area_norm:
                return False
            if (
                year is not None
                or year_min is not None
                or year_max is not None
            ) and not year_matches(
                split_venue(doc.venue)[1],
                year=year,
                year_min=year_min,
                year_max=year_max,
            ):
                return False
            if (keywords_any or keywords_all) and not keywords_match(
                doc.keywords,
                keywords_any=keywords_any,
                keywords_all=keywords_all,
            ):
                return False
            if distinction and not distinction_matches(
                self._doc_distinctions(doc.doc_id), distinction
            ):
                return False
            return True

        if not query_clean:
            if not distinction:
                return []
            matched_docs = [doc for doc in docs.values() if _matches_facets(doc)]
            matched_docs.sort(
                key=lambda d: (
                    distinction_rank(self._doc_distinctions(d.doc_id)),
                    -(split_venue(d.venue)[1] or 0),
                    d.title.casefold(),
                )
            )
            return [
                self._to_hit(self._doc_to_result(doc, score=1.0))
                for doc in matched_docs[:top_k]
            ]

        expanded_query = expand_bilingual_query(query_clean)
        scores = self._bm25_scores(expanded_query)
        if not scores:
            return []

        has_facets = any(
            x is not None
            for x in (
                venue, area, year, year_min, year_max, keywords_any, keywords_all, distinction
            )
        )
        if has_facets:
            scores = {
                doc_id: score
                for doc_id, score in scores.items()
                if _matches_facets(docs[doc_id])
            }

        if not scores:
            return []

        ranked = nlargest(top_k, scores.items(), key=lambda x: x[1])
        hits = [
            self._to_hit(self._doc_to_result(docs[doc_id], score=round(score, 4)))
            for doc_id, score in ranked
        ]
        return hits

    # ── get_note ──

    def _ensure_lookup(self):
        """Build the arXiv, path and venue lookups together on first use."""
        if self._lookup is None:
            by_arxiv: dict[str, IndexDocument] = {}
            by_path: dict[str, IndexDocument] = {}
            by_venue_arxiv: dict[tuple[str, str], list[str]] = {}
            for doc in self.engine.index.documents.values():
                path = doc.filepath.replace("\\", "/")
                if doc.arxiv_id:
                    norm_id = normalize_arxiv_id(doc.arxiv_id)
                    by_arxiv.setdefault(norm_id, doc)
                    key = (doc.venue.casefold(), norm_id)
                    by_venue_arxiv.setdefault(key, []).append(path)
                by_path.setdefault(path, doc)
            self._lookup = by_arxiv, by_path, {k: tuple(v) for k, v in by_venue_arxiv.items()}
        return self._lookup

    def note_paths(self, venue: str, arxiv_id: str) -> tuple[str, ...]:
        _, _, by_venue_arxiv = self._ensure_lookup()
        return by_venue_arxiv.get((venue.casefold(), normalize_arxiv_id(arxiv_id)), ())

    def _resolve_doc(self, id_or_filepath: str) -> IndexDocument | None:
        """Return the document for an arXiv ID or a relative note path."""
        if not id_or_filepath or not id_or_filepath.strip():
            return None
        by_arxiv, by_path, _ = self._ensure_lookup()
        cleaned = id_or_filepath.strip()
        return by_arxiv.get(normalize_arxiv_id(cleaned)) or by_path.get(cleaned.replace("\\", "/"))

    def get_doc(self, id_or_filepath: str) -> SearchResult | None:
        """Look up a single document by arxiv_id OR filepath.

        Returns the raw vendored ``SearchResult`` (without a score), or ``None``
        if not found. Use ``get_hit()`` if you need the wrapped ``NoteHit``.
        """
        doc = self._resolve_doc(id_or_filepath)
        return self._doc_to_result(doc, score=0.0) if doc is not None else None

    def get_hit(self, id_or_filepath: str) -> NoteHit | None:
        r = self.get_doc(id_or_filepath)
        return self._to_hit(r) if r else None

    # ── find_similar v2 ──

    def find_similar(
        self,
        id_or_filepath: str,
        *,
        top_k: int = 10,
        scope: str = "all",
        diversify: bool = True,
    ) -> list[NoteHit]:
        """Find papers similar to a given note.

        Improvements over the upstream ``SearchEngine.similar_notes``:

        1. Weighted query (``keywords ×3 + title ×2 + summary ×1``) with
           stopword stripping and a 60-token cap.
        2. BM25 top-200 candidates re-scored with
           ``score = bm25 + α · top_bm25 · jaccard(keywords)``.
        3. Multiplicative ``same_area`` (``×1.30``) / ``same_venue`` (``×1.10``)
           boosts.
        4. Optional MMR diversification (``λ = 0.7``) over title+keyword token
           sets, to suppress near-duplicate clumps.

        Parameters
        ----------
        id_or_filepath:
            Either the arxiv id (e.g. ``2503.12345``) or the index filepath
            (e.g. ``CVPR2025/llm_agent/foo.md``).
        top_k:
            Final number of papers to return.
        scope:
            One of ``"all"``, ``"same_area"``, ``"same_venue"``. Acts as a
            pre-filter on the candidate pool.
        diversify:
            If True (default), apply MMR. If False, return the top-k by
            relevance-only score.
        """
        target = self.get_doc(id_or_filepath)
        if target is None:
            return []

        scope = scope or "all"
        if scope not in {"all", "same_area", "same_venue"}:
            raise ValueError(f"scope must be 'all'|'same_area'|'same_venue', got {scope!r}")

        # ── 1) Build weighted, deduped, stopword-stripped query ──
        token_weights = self._build_similarity_weights(target)
        if not token_weights:
            return []

        # ── 2) BM25 candidate pool (excluding self) ──
        raw_scores = self._bm25_scores_for_weights(token_weights)
        docs = self.engine.index.documents
        # Filter self + scope BEFORE taking RERANK_POOL so scoped queries
        # (same_area / same_venue) still get a full candidate pool.
        scoped_items: list[tuple[int, float]] = []
        for doc_id, score in raw_scores.items():
            doc = docs[doc_id]
            if doc.filepath == target.filepath:
                continue
            if scope == "same_area" and doc.area != target.area:
                continue
            if scope == "same_venue" and doc.venue != target.venue:
                continue
            scoped_items.append((doc_id, score))
        if not scoped_items:
            return []

        ranked = nlargest(RERANK_POOL, scoped_items, key=lambda x: x[1])
        candidates = [
            self._doc_to_result(docs[doc_id], score=round(score, 4))
            for doc_id, score in ranked
        ]

        top_bm25 = candidates[0].score or 1.0
        target_kws = {kw.strip().lower() for kw in target.keywords if kw.strip()}

        # ── 3) Re-score: BM25 + Jaccard(keywords) bonus + area/venue boost ──
        rescored: list[tuple[float, SearchResult]] = []
        for c in candidates:
            cand_kws = {kw.strip().lower() for kw in c.keywords if kw.strip()}
            jacc = _jaccard(target_kws, cand_kws)
            score = c.score + KEYWORD_BOOST_ALPHA * top_bm25 * jacc

            boost = 1.0
            if c.area and c.area == target.area:
                boost += SAME_AREA_BOOST
            if c.venue and c.venue == target.venue:
                boost += SAME_VENUE_BOOST
            score *= boost

            rescored.append((score, c))

        rescored.sort(key=lambda x: -x[0])

        # ── 4) Optionally diversify with MMR over title+keyword token sets ──
        if diversify and len(rescored) > top_k:
            chosen = _mmr_select(rescored, top_k=top_k, lam=MMR_LAMBDA)
        else:
            chosen = [(score, c) for score, c in rescored[:top_k]]

        return [self._to_hit(self._with_score(c, score)) for score, c in chosen]

    # ── internals ──

    def _build_similarity_weights(self, target: SearchResult) -> dict[str, float]:
        """Return a deduped, weighted, stopword-stripped token dictionary.

        Tokenizes each field independently using the index tokenizer so CJK
        bigrams only come from adjacent characters within the same phrase,
        never from repeated or reordered query tokens.
        """
        tokens: dict[str, float] = {}
        tokenize = self.engine.index.tokenize

        def _add(text: str, weight: float) -> None:
            for tok in tokenize(text):
                if tok in _STOPWORDS_EN or tok in _STOPWORDS_ZH:
                    continue
                tokens[tok] = max(tokens.get(tok, 0.0), weight)

        for kw in target.keywords:
            _add(kw, 3.0)
        _add(target.title, 2.0)
        _add(target.summary, 1.0)

        if not tokens:
            return {}

        # Sort by weight descending, cap at QUERY_TOKEN_CAP unique tokens
        ranked = sorted(tokens.items(), key=lambda kv: -kv[1])[:QUERY_TOKEN_CAP]
        return dict(ranked)

    @staticmethod
    def _doc_to_result(doc, *, score: float) -> SearchResult:
        return SearchResult(
            doc_id=doc.doc_id,
            score=score,
            title=doc.title,
            filepath=doc.filepath,
            venue=doc.venue,
            area=doc.area,
            arxiv_id=doc.arxiv_id,
            summary=doc.summary,
            keywords=list(doc.keywords),
        )

    @staticmethod
    def _with_score(r: SearchResult, score: float) -> SearchResult:
        return SearchResult(
            doc_id=r.doc_id,
            score=round(score, 4),
            title=r.title,
            filepath=r.filepath,
            venue=r.venue,
            area=r.area,
            arxiv_id=r.arxiv_id,
            summary=r.summary,
            keywords=list(r.keywords),
        )

    def _doc_distinctions(self, doc_id: int) -> tuple[str, ...]:
        dist_map = getattr(self.engine.index, "distinctions", None)
        return dist_map.get(doc_id, ()) if dist_map else ()

    def _to_hit(self, r: SearchResult) -> NoteHit:
        series, year = split_venue(r.venue)
        return NoteHit(
            title=r.title,
            arxiv_id=r.arxiv_id,
            venue=r.venue,
            area=r.area,
            venue_series=series,
            year=year,
            summary=r.summary,
            score=float(r.score or 0.0),
            filepath=r.filepath,
            keywords=tuple(r.keywords),
            source_url=url_from_filepath(r.filepath, lang=self.lang),
            distinctions=self._doc_distinctions(r.doc_id),
            language_actual=self.lang,
            confidence="manual_curated",
        )


# ─── module-level helpers ───


def _tokenize_for_query(text: str) -> list[str]:
    """Unigram tokenization for query/candidate token sets.

    Delegates to the vendored :meth:`SearchIndex.tokenize` so query-time and
    index-time tokenization can never drift. (The engine re-tokenizes the
    joined query with CJK bigrams at search time; here we only need unigrams
    for the weighted query bag and the MMR candidate token sets.)
    """
    return SearchIndex.tokenize(text)


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    if inter == 0:
        return 0.0
    return inter / len(a | b)


def _mmr_select(
    scored: list[tuple[float, SearchResult]],
    *,
    top_k: int,
    lam: float,
) -> list[tuple[float, SearchResult]]:
    """Maximal Marginal Relevance selection over title+keyword token sets.

    Adapted from Carbonell & Goldstein (1998). Similarity between candidates
    is Jaccard over the merged token set of ``title`` + ``keywords``.
    """
    if not scored or top_k <= 0:
        return []

    rel = {idx: score for idx, (score, _) in enumerate(scored)}
    tokens_of = {
        idx: _candidate_tokens(c) for idx, (_, c) in enumerate(scored)
    }
    max_rel = max(rel.values()) or 1.0

    chosen: list[int] = []
    remaining = set(range(len(scored)))

    while remaining and len(chosen) < top_k:
        best_idx, best_mmr = None, -1e18
        for idx in remaining:
            sim_to_chosen = 0.0
            if chosen:
                sim_to_chosen = max(
                    _jaccard(tokens_of[idx], tokens_of[c]) for c in chosen
                )
            mmr = lam * (rel[idx] / max_rel) - (1 - lam) * sim_to_chosen
            if mmr > best_mmr:
                best_mmr, best_idx = mmr, idx
        assert best_idx is not None
        chosen.append(best_idx)
        remaining.remove(best_idx)

    return [scored[i] for i in chosen]


def _candidate_tokens(r: SearchResult) -> set[str]:
    bag: set[str] = set()
    for tok in _tokenize_for_query(r.title):
        if tok not in _STOPWORDS_EN and tok not in _STOPWORDS_ZH:
            bag.add(tok)
    for kw in r.keywords:
        for tok in _tokenize_for_query(kw):
            bag.add(tok)
    return bag
