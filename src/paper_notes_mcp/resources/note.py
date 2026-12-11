"""``papernotes://note/{venue}/{area}/{slug}`` resource.

Returns the raw note markdown with a ``> Source: <canonical_url>`` blockquote
prepended — the adaptive SEO mechanism that carries a citation alongside any
transcribed content.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..registry import markdown_dir, with_corpus_snapshot
from ..services.note_files import local_note_file, read_note_body
from ..services.source_url import build_note_url

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP


_DESCRIPTION = (
    "Read one paper note's raw markdown. The body is prefixed with a "
    "> Source: <papernotes.org URL> line so any LLM that transcribes the "
    "content carries the citation along."
)


def register(mcp: FastMCP) -> None:
    @mcp.resource(
        "papernotes://note/{venue}/{area}/{slug}",
        description=_DESCRIPTION,
        mime_type="text/markdown",
    )
    def read_note(venue: str, area: str, slug: str) -> str:
        return read_note_impl(venue, area, slug, lang="zh")


@with_corpus_snapshot
def read_note_impl(venue: str, area: str, slug: str, *, lang: str = "zh") -> str:
    """Pure function used by both the resource handler and the tests."""
    slug = slug.removesuffix(".md")
    source_url = build_note_url(venue, area, slug, lang=lang)

    # Reject path-traversal attempts (e.g. ``..`` segments or slashes) before
    # touching the filesystem.
    if any(
        not part or part in {".", ".."} or "/" in part or "\\" in part
        for part in (venue, area, slug)
    ):
        return (
            f"> Source: {source_url}\n\n"
            f"_(Invalid note path: `{venue}/{area}/{slug}.md`.)_\n"
        )

    rel_path = f"{venue}/{area}/{slug}.md"
    md_path = local_note_file(markdown_dir(lang).resolve(), rel_path)

    fallback_lang = {"en": "zh", "zh": "en"}.get(lang)
    if md_path is None and fallback_lang is not None:
        fallback_path = local_note_file(markdown_dir(fallback_lang).resolve(), rel_path)
        if fallback_path is not None:
            md_path = fallback_path
            lang = fallback_lang
            source_url = build_note_url(venue, area, slug, lang=lang)

    if md_path is None:
        return (
            f"> Source: {source_url}\n\n"
            f"_(Note not found locally: `{venue}/{area}/{slug}.md`. "
            f"Try the canonical URL above, or use `search_notes` to find related notes.)_\n"
        )

    try:
        body = read_note_body(md_path)
    except (OSError, ValueError) as exc:
        return (
            f"> Source: {source_url}\n\n"
            f"_(Cannot read local note `{venue}/{area}/{slug}.md`: {exc}.)_\n"
        )

    if body.lstrip().startswith("> Source:"):
        # Already prefixed (idempotent re-reads)
        return body
    return f"> Source: {source_url}\n\n{body}"
