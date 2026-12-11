"""Allow ``python -m paper_notes_mcp`` to boot the stdio MCP server."""

from .server import main

if __name__ == "__main__":  # pragma: no cover
    main()
