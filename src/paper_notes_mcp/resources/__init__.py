"""Resource URI registry — every resource auto-prepends a Source line."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP


def register_all(mcp: FastMCP) -> None:
    """Register every Phase 0 resource on the given FastMCP instance."""
    from . import note, topic, venue

    note.register(mcp)
    topic.register(mcp)
    venue.register(mcp)
