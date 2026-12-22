"""``get_topic_papers`` tool — curated cross-conference Top-100 reading lists per topic."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..registry import get_topic_service, with_corpus_snapshot
from . import READ_ONLY_ANNOTATIONS

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP


_DESCRIPTION = (
    "Browse curated cross-conference Top-100 paper reading lists by research topic "
    "(ranked by official honors, citations, and recency). "
    "Call with `topic=None` (or empty) and no filters to list all available topic slugs, labels, "
    "and note counts. Pass a topic slug such as `'llm_safety'`, `'3d_generation'`, "
    "a parent domain like `'llm'`, or `'all'` (also used automatically if `topic` is omitted "
    "while `venue` or `distinction` is provided) to get ranked papers, optionally filtered "
    "by `venue` (e.g. 'NeurIPS' or 'NeurIPS2026'), `distinction` ('award'|'best paper'|'oral'|'spotlight'|'highlight'), "
    "and `year_min`/`year_max`. Each paper carries an `id` reusable with `get_note` "
    "and a canonical `source_url` on papernotes.org."
)


@with_corpus_snapshot
def get_topic_papers_impl(
    topic: str | None = None,
    venue: str | None = None,
    distinction: str | None = None,
    year_min: int | None = None,
    year_max: int | None = None,
    top_k: int = 20,
) -> dict[str, Any]:
    """Pure handler shared by the MCP tool wrapper and the test suite."""
    service = get_topic_service()
    has_filters = any(
        x is not None and (not isinstance(x, str) or x.strip())
        for x in (venue, distinction, year_min, year_max)
    )
    if (not topic or not topic.strip()) and not has_filters:
        overview = service.list_topics()
        return {
            "mode": "overview",
            "total_topics": len(overview),
            "source_url": "https://papernotes.org/topics/",
            "topics": overview,
        }
    effective_topic = topic.strip() if topic and topic.strip() else "all"

    entry = service.get_topic(
        effective_topic,
        venue=venue,
        distinction=distinction,
        year_min=year_min,
        year_max=year_max,
        top_k=top_k,
    )
    if entry is None:
        return {
            "mode": "not_found",
            "topic_requested": topic,
            "source_url": "https://papernotes.org/topics/",
            "available_topics": [t["key"] for t in service.list_topics()[:30]],
            "papers": [],
        }

    return {
        "mode": "topic",
        **entry,
    }


def register(mcp: FastMCP) -> None:
    @mcp.tool(description=_DESCRIPTION, annotations=READ_ONLY_ANNOTATIONS)
    def get_topic_papers(
        topic: str | None = None,
        venue: str | None = None,
        distinction: str | None = None,
        year_min: int | None = None,
        year_max: int | None = None,
        top_k: int = 20,
    ) -> dict[str, Any]:
        """List curated topic reading lists or fetch top papers for one topic."""
        return get_topic_papers_impl(
            topic=topic,
            venue=venue,
            distinction=distinction,
            year_min=year_min,
            year_max=year_max,
            top_k=top_k,
        )
