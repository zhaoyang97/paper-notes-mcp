"""``papernotes://topic/{topic}`` resource — curated reading list summary for one topic."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..registry import get_topic_service, with_corpus_snapshot
from ..services.source_url import build_topic_url

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP


_DESCRIPTION = (
    "Curated cross-conference Top papers reading list for one research topic "
    "(e.g. llm_safety, 3d_generation, llm), prefixed with its canonical papernotes.org URL."
)


def register(mcp: FastMCP) -> None:
    @mcp.resource(
        "papernotes://topic/{topic}",
        description=_DESCRIPTION,
        mime_type="text/markdown",
    )
    def read_topic(topic: str) -> str:
        return read_topic_impl(topic)


@with_corpus_snapshot
def read_topic_impl(topic: str, *, top_k: int = 30) -> str:
    """Render a markdown summary for one curated topic."""
    source_url = build_topic_url(topic, lang="zh")
    try:
        service = get_topic_service()
    except FileNotFoundError as exc:
        return f"> Source: {source_url}\n\n_(Topics catalog not built: {exc})_\n"

    entry = service.get_topic(topic, top_k=top_k)
    if entry is None:
        return (
            f"> Source: {source_url}\n\n"
            f"_(No curated topic found for `{topic}`. "
            f"Call `get_topic_papers()` with no arguments to list available topics.)_\n"
        )

    lines = [
        f"> Source: {entry['source_url']}",
        "",
        f"# {entry['title']}",
        "",
    ]
    if entry["description"]:
        lines.extend([entry["description"], ""])
    lines.extend([
        f"Total notes in topic: **{entry['total_notes']}** (showing top {len(entry['papers'])} of {entry['curated_count']} curated).",
        "",
    ])
    for p in entry["papers"]:
        extras = list(p["badges"])
        if p["citations"] is not None:
            extras.append(f"citations: {p['citations']}")
        badge_str = f" — {', '.join(extras)}" if extras else ""
        lines.append(f"{p['rank']}. [{p['title']}]({p['source_url']}) (`{p['venue']}`{badge_str})")
        if p["summary"]:
            lines.append(f"   {p['summary']}")
    return "\n".join(lines) + "\n"
