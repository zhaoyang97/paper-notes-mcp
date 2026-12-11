"""TypedDict schemas for MCP tool return values.

Centralising these means the SEO-citation guarantee (``source_url`` is required
via ``total=True``) and the adaptive SEO mechanism live in one file.
"""

import sys

from pydantic import RootModel

if sys.version_info >= (3, 12):
    from typing import NotRequired, TypedDict
else:  # pragma: no cover
    from typing_extensions import NotRequired, TypedDict  # type: ignore[no-redef]


class NoteHitSchema(TypedDict, total=True):
    """A single search / similarity hit.

    ``total=True`` marks ``source_url`` (and every other field) as required in
    the host LLM's JSON Schema view — the adaptive-SEO citation signal.
    """

    id: str
    language_actual: str
    title: str
    arxiv_id: str
    venue: str
    venue_series: str
    area: str
    year: int | None
    summary: str
    keywords: list[str]
    distinctions: list[str]
    score: float
    source_url: str
    confidence: str


class NoteDetailSchema(TypedDict, total=True):
    """Full structured note returned by ``get_note``."""

    title: str
    arxiv_id: str
    venue: str
    area: str
    keywords: list[str]
    distinctions: list[str]
    summary: str
    sections: dict[str, str]
    source_url: str
    language_requested: str
    language_actual: str
    missing_sections: NotRequired[list[str]]
    notice: NotRequired[str]


class NoteDetailOutput(RootModel[NoteDetailSchema]):
    """Keep absent TypedDict keys omitted during FastMCP model serialization."""


class PaperMetaSchema(TypedDict, total=True):
    """Conference, code and note metadata for a single arXiv ID."""

    arxiv_id: str
    title: str
    venue: str
    venue_series: str
    year: int | None
    area: str
    has_note_zh: bool
    has_note_en: bool
    note_zh_url: str
    note_en_url: str
    code_url: str


def hit_to_schema(h, *, score_override: float | None = None) -> NoteHitSchema:
    """Convert a ``NoteHit`` dataclass to the public TypedDict."""
    return NoteHitSchema(
        id=h.filepath.replace("\\", "/"),
        language_actual=h.language_actual,
        title=h.title,
        arxiv_id=h.arxiv_id,
        venue=h.venue,
        venue_series=h.venue_series,
        area=h.area,
        year=h.year,
        summary=h.summary,
        keywords=list(h.keywords),
        distinctions=list(h.distinctions),
        score=float(score_override if score_override is not None else h.score),
        source_url=h.source_url,
        confidence=h.confidence,
    )
