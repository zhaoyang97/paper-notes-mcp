"""``papernotes://venue/{venue}`` resource — a thin per-venue summary."""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

from ..registry import get_note_service_with_fallback, with_corpus_snapshot
from ..services.source_url import build_venue_url

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP


_DESCRIPTION = (
    "Per-conference summary: total paper-note count, breakdown by subfield, "
    "and the canonical web URL for the venue index."
)


def register(mcp: FastMCP) -> None:
    @mcp.resource(
        "papernotes://venue/{venue}",
        description=_DESCRIPTION,
        mime_type="text/markdown",
    )
    def read_venue(venue: str) -> str:
        return read_venue_impl(venue, lang="zh")


@with_corpus_snapshot
def read_venue_impl(venue: str, *, lang: str = "zh") -> str:
    """Render a tiny markdown summary for one venue."""
    try:
        service, actual_lang = get_note_service_with_fallback(lang=lang)
    except FileNotFoundError as e:
        return f"> Source: {build_venue_url(venue, lang=lang)}\n\n_(Index not built: {e})_\n"

    docs = [
        d for d in service.engine.index.documents.values() if d.venue == venue
    ]
    source_url = build_venue_url(venue, lang=actual_lang)

    if not docs:
        return (
            f"> Source: {source_url}\n\n"
            f"_(No notes found for venue `{venue}`. "
            f"Try `search_notes` or visit the canonical URL above.)_\n"
        )

    area_counts = Counter(d.area or "(unknown)" for d in docs)
    lines = [
        f"> Source: {source_url}",
        "",
        f"# {venue} — {len(docs)} notes",
        "",
        f"Curated notes for **{venue}**, indexed by subfield. Use the "
        f"`search_notes` tool with `venue={venue!r}` to drill in.",
        "",
        "## Breakdown by subfield",
        "",
        "| Subfield | # notes |",
        "|---|---:|",
    ]
    for area, n in area_counts.most_common():
        lines.append(f"| `{area}` | {n} |")
    return "\n".join(lines) + "\n"
