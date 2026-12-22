"""Resolve paper metadata from the catalog and local note indexes."""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from ..registry import get_note_service, get_paper_list, with_corpus_snapshot
from ..schemas import PaperMetaSchema
from ..services.facets import split_venue
from ..services.note_service import normalize_arxiv_id
from . import READ_ONLY_ANNOTATIONS

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP


_DESCRIPTION = (
    "Look up offline metadata for a single paper by arXiv ID: conference venue, "
    "subfield, curated Chinese/English note availability and canonical URLs, "
    "and code repository link when present in the local catalog. "
    "Accepts plain IDs (e.g. '2503.12345'), versioned IDs ('2503.12345v2'), "
    "or 'arXiv:'-prefixed IDs; version suffixes and prefixes are normalized automatically. "
    "Read-only, idempotent, requires no authentication or network calls; if the ID is "
    "not found in the installed corpus, returns an object with empty strings, null `year`, "
    "and false note flags rather than raising an error. "
    "Use this when you already have an arXiv ID and only need venue, URLs, or code links; "
    "use `get_note` to read note sections, `search_notes` for keyword search, or "
    "`list_papers` to browse multiple papers by venue or filter."
)

_ARXIV_ID_DESCRIPTION = (
    "Single arXiv identifier to resolve. Accepts canonical IDs like '2503.12345', "
    "versioned IDs like '2503.12345v2', or prefixed forms like 'arXiv:2503.12345' "
    "(prefix and version suffix are stripped before lookup)."
)


@with_corpus_snapshot
def get_paper_meta_impl(arxiv_id: str) -> PaperMetaSchema:
    """Pure handler shared by the MCP tool wrapper and the test suite."""
    arxiv_id = normalize_arxiv_id(arxiv_id)
    zh_hit = _try_lookup("zh", arxiv_id)
    en_hit = _try_lookup("en", arxiv_id, venue=zh_hit.venue if zh_hit else None)
    base = zh_hit or en_hit
    try:
        paper = get_paper_list().get_meta(arxiv_id, venue=base.venue if base else None)
    except FileNotFoundError:
        paper = None
    if base is None and paper is None:
        return PaperMetaSchema(
            arxiv_id=arxiv_id,
            title="",
            venue="",
            venue_series="",
            year=None,
            area="",
            has_note_zh=False,
            has_note_en=False,
            note_zh_url="",
            note_en_url="",
            code_url="",
        )

    fallback = paper or {}
    venue = base.venue if base else fallback["venue"]
    series, year = split_venue(venue)
    zh_url = zh_hit.source_url if zh_hit else (paper["note_zh_url"] if paper else "")
    en_url = en_hit.source_url if en_hit else (paper["note_en_url"] if paper else "")
    return PaperMetaSchema(
        arxiv_id=arxiv_id,
        title=base.title if base else fallback["title"],
        venue=venue,
        venue_series=series,
        year=year,
        area=base.area if base else next(iter(fallback["topics"]), ""),
        has_note_zh=bool(zh_url),
        has_note_en=bool(en_url),
        note_zh_url=zh_url,
        note_en_url=en_url,
        code_url=paper["code_url"] if paper else "",
    )


def register(mcp: FastMCP) -> None:
    @mcp.tool(description=_DESCRIPTION, annotations=READ_ONLY_ANNOTATIONS)
    def get_paper_meta(
        arxiv_id: Annotated[str, Field(description=_ARXIV_ID_DESCRIPTION)],
    ) -> PaperMetaSchema:
        """Resolve an arxiv_id to its note URLs and metadata."""
        return get_paper_meta_impl(arxiv_id=arxiv_id)


def _try_lookup(lang: str, arxiv_id: str, *, venue: str | None = None):
    try:
        service = get_note_service(lang=lang)
    except FileNotFoundError:
        return None
    if venue is not None:
        paths = service.note_paths(venue, arxiv_id)
        return service.get_hit(paths[0]) if paths else None
    return service.get_hit(arxiv_id)
