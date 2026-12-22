"""Tool registry — every tool is a thin adapter over the service layer."""

from __future__ import annotations

from typing import TYPE_CHECKING

from mcp.types import ToolAnnotations

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP

READ_ONLY_ANNOTATIONS = ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False,
)


def register_all(mcp: FastMCP) -> None:
    """Register every Phase 0 tool on the given FastMCP instance."""
    from . import (
        find_similar,
        get_note,
        get_paper_meta,
        get_topic_papers,
        list_papers,
        search_notes,
    )

    search_notes.register(mcp)
    get_note.register(mcp)
    find_similar.register(mcp)
    list_papers.register(mcp)
    get_paper_meta.register(mcp)
    get_topic_papers.register(mcp)
