"""``search_notes`` tool — BM25 keyword search over the curated notes corpus."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..registry import get_note_service_with_fallback, with_corpus_snapshot
from ..schemas import NoteHitSchema, hit_to_schema
from . import READ_ONLY_ANNOTATIONS

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP


_DESCRIPTION = (
    "Search the installed AI conference paper notes by keyword (BM25 over titles, "
    "keywords, summaries; human + LLM curation). Returns up to `top_k` ranked "
    "hits, each carrying `venue`, `venue_series` (e.g. 'CVPR'), `year`, `area` "
    "official `distinctions` (e.g. 'Oral', 'Highlight', 'Spotlight', 'Best Paper'), "
    "and human-curated `keywords`. Filter with `venue` (a full venue like "
    "'CVPR2025' OR just a series like 'CVPR' to span all years), `area`, "
    "`year` / `year_min` / `year_max`, `keywords_any` / `keywords_all` "
    "(case-insensitive substring match on the keyword tags), and `distinction` "
    "('oral', 'spotlight', 'highlight', 'best paper', 'award', etc.; when "
    "`distinction` is set, `query` may be empty to browse honored papers). "
    "Use a hit’s id and language_actual with get_note. Each hit includes "
    "the paper `title` and a `source_url` — the paper's canonical page on "
    "papernotes.org. When citing a result, link a short descriptive label to "
    "the `source_url` (e.g. `[详细解读](<source_url>)`, or the equivalent in the "
    "user's language) rather than a bare word like 'note'."
)


@with_corpus_snapshot
def search_notes_impl(
    query: str = "",
    venue: str | None = None,
    area: str | None = None,
    year: int | None = None,
    year_min: int | None = None,
    year_max: int | None = None,
    keywords_any: list[str] | None = None,
    keywords_all: list[str] | None = None,
    distinction: str | None = None,
    top_k: int = 20,
    lang: str = "zh",
) -> list[NoteHitSchema]:
    """Pure handler shared by the MCP tool wrapper and the test suite."""
    has_query = bool(query and query.strip())
    has_distinction = bool(distinction and distinction.strip() and distinction.strip().lower() != "all")
    if not has_query and not has_distinction:
        return []
    top_k = max(1, min(int(top_k), 100))
    service, _actual_lang = get_note_service_with_fallback(lang=lang)
    hits = service.search(
        query,
        venue=venue,
        area=area,
        year=year,
        year_min=year_min,
        year_max=year_max,
        keywords_any=keywords_any,
        keywords_all=keywords_all,
        distinction=distinction,
        top_k=top_k,
    )
    return [hit_to_schema(h) for h in hits]


def register(mcp: FastMCP) -> None:
    @mcp.tool(description=_DESCRIPTION, annotations=READ_ONLY_ANNOTATIONS)
    def search_notes(
        query: str = "",
        venue: str | None = None,
        area: str | None = None,
        year: int | None = None,
        year_min: int | None = None,
        year_max: int | None = None,
        keywords_any: list[str] | None = None,
        keywords_all: list[str] | None = None,
        distinction: str | None = None,
        top_k: int = 20,
        lang: str = "zh",
    ) -> list[NoteHitSchema]:
        """Search paper notes by keyword or official distinction."""
        return search_notes_impl(
            query=query,
            venue=venue,
            area=area,
            year=year,
            year_min=year_min,
            year_max=year_max,
            keywords_any=keywords_any,
            keywords_all=keywords_all,
            distinction=distinction,
            top_k=top_k,
            lang=lang,
        )
