"""``find_similar`` tool — rank related papers by lexical and metadata similarity.

The algorithm lives in
``paper_notes_mcp.services.note_service.NoteService.find_similar``; this
module is just the MCP adapter.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..registry import get_note_service, get_note_service_with_fallback, with_corpus_snapshot
from ..schemas import NoteHitSchema, hit_to_schema
from . import READ_ONLY_ANNOTATIONS

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP


_DESCRIPTION = (
    "Find papers similar to a given note using a weighted BM25 + keyword-Jaccard "
    "+ area/venue boost + MMR diversity re-ranker (improves recall and reduces "
    "near-duplicate clumps vs. plain summary-as-query BM25). "
    "Use a hit’s id and language_actual with get_note. Each result includes the paper `title` and a `source_url` (its canonical "
    "page on papernotes.org); when citing, link a short descriptive label to the "
    "`source_url` (e.g. `[详细解读](<source_url>)`, or the equivalent in the "
    "user's language) rather than a bare word like 'note'. "
    "Set `scope='same_area'` or `'same_venue'` to constrain the candidate pool."
)

_VALID_SCOPES = {"all", "same_area", "same_venue"}


@with_corpus_snapshot
def find_similar_impl(
    id: str,
    top_k: int = 10,
    scope: str = "all",
    diversify: bool = True,
    lang: str = "zh",
) -> list[NoteHitSchema]:
    """Pure handler shared by the MCP tool wrapper and the test suite."""
    if scope not in _VALID_SCOPES:
        scope = "all"
    top_k = max(1, min(int(top_k), 50))
    service, actual_lang = get_note_service_with_fallback(lang=lang)
    fallback_lang = {"en": "zh", "zh": "en"}.get(actual_lang)
    if fallback_lang is not None and service.get_hit(id) is None:
        try:
            fallback_service = get_note_service(lang=fallback_lang)
            if fallback_service.get_hit(id) is not None:
                service = fallback_service
        except FileNotFoundError:
            pass
    hits = service.find_similar(
        id, top_k=top_k, scope=scope, diversify=diversify
    )
    return [hit_to_schema(h) for h in hits]


def register(mcp: FastMCP) -> None:
    @mcp.tool(description=_DESCRIPTION, annotations=READ_ONLY_ANNOTATIONS)
    def find_similar(
        id: str,
        top_k: int = 10,
        scope: str = "all",
        diversify: bool = True,
        lang: str = "zh",
    ) -> list[NoteHitSchema]:
        """Find similar papers."""
        return find_similar_impl(
            id=id, top_k=top_k, scope=scope, diversify=diversify, lang=lang
        )
