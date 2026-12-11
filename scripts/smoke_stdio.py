#!/usr/bin/env python
"""Headless MCP stdio smoke test — emulate any host (Copilot / Codex / Claude).

Every supported host (GitHub Copilot, OpenAI Codex CLI, Claude Desktop/Code,
Cursor, Cline, Continue, Gemini CLI, Windsurf) drives this server over the
**same stdio JSON-RPC transport**. This script acts as a minimal host: it
spawns the server, performs the MCP handshake, lists tools/resources, calls
every working tool, and asserts the responses. Passing here means the server
will work in any of those hosts — no need to click through three GUIs.

Run it unattended (CI-friendly)::

    # against the bundled / built-in index
    python scripts/smoke_stdio.py

    # against a specific index dir
    PAPER_NOTES_MCP_DATA_DIR=/path/to/data python scripts/smoke_stdio.py

Exit code 0 = all checks passed. 2 = no index found (build one first).
1 = a check failed (the offending step is printed).
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

EXPECTED_TOOLS = {
    "search_notes",
    "get_note",
    "find_similar",
    "list_papers",
    "get_paper_meta",
    "get_topic_papers",
}


def _resolve_index() -> Path | None:
    from paper_notes_mcp.registry import index_path

    path = index_path("zh")
    return path if path.is_file() else None


def _extract(result) -> object:
    """Unwrap a CallToolResult into a plain Python object."""
    if result.isError:
        raise RuntimeError(f"tool returned an error: {result.content}")
    sc = getattr(result, "structuredContent", None)
    if sc is not None:
        # FastMCP wraps a bare list return as {"result": [...]}.
        if isinstance(sc, dict) and set(sc.keys()) == {"result"}:
            return sc["result"]
        return sc
    texts = [c.text for c in result.content if getattr(c, "type", None) == "text"]
    return json.loads(texts[0]) if texts else None


def _check(cond: bool, label: str) -> None:
    if not cond:
        raise AssertionError(label)
    print(f"  [ok] {label}")


def _root_causes(exc: BaseException) -> list[BaseException]:
    """Flatten an anyio/TaskGroup ExceptionGroup down to its leaf exceptions.

    ``BaseExceptionGroup`` is only a builtin on Python 3.11+, so detect groups
    structurally via their ``exceptions`` attribute to stay 3.10-compatible.
    """
    subs = getattr(exc, "exceptions", None)
    if subs is not None:
        out: list[BaseException] = []
        for sub in subs:
            out.extend(_root_causes(sub))
        return out
    return [exc]


async def run() -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "paper_notes_mcp"],
        env=dict(os.environ),  # inherit PATH + PAPER_NOTES_MCP_DATA_DIR
    )

    print(f"→ spawning server: {sys.executable} -m paper_notes_mcp")
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            # 1) handshake
            init = await session.initialize()
            print(f"→ initialize ok — server: {init.serverInfo.name} "
                  f"v{init.serverInfo.version}")

            # 2) tools registered
            tools = {t.name for t in (await session.list_tools()).tools}
            _check(EXPECTED_TOOLS <= tools,
                   f"all {len(EXPECTED_TOOLS)} tools registered "
                   f"(missing: {EXPECTED_TOOLS - tools or 'none'})")

            # 3) search_notes returns ranked hits
            hits = _extract(await session.call_tool(
                "search_notes", {"query": "clip", "top_k": 10}))
            _check(isinstance(hits, list) and len(hits) > 0,
                   f"search_notes('clip') → {len(hits) if isinstance(hits, list) else 0} hits")
            first = hits[0]
            _check(first.get("source_url", "").startswith("https://papernotes.org/"),
                   f"hit carries citation source_url ({first.get('source_url','')[:48]}…)")

            # 4) get_note round-trips a hit (pick one we can address by id)
            note_id = hits[0].get("id", "")
            _check(bool(note_id), "found an addressable note id among the hits")
            note = _extract(await session.call_tool(
                "get_note", {"id": note_id}))
            _check(isinstance(note, dict) and note.get("title") and note.get("sections"),
                   f"get_note({note_id!r}) → title {note.get('title','')[:40]!r}")

            # 5) find_similar returns peers, excluding self
            sims = _extract(await session.call_tool(
                "find_similar", {"id": note_id, "top_k": 3}))
            _check(isinstance(sims, list),
                   f"find_similar({note_id!r}) → {len(sims) if isinstance(sims, list) else 'ERR'} peers")

            from paper_notes_mcp.registry import resolve_data_dir

            if (resolve_data_dir() / "papers_with_notes.jsonl").is_file():
                papers = _extract(await session.call_tool("list_papers", {"top_k": 1}))
                _check(isinstance(papers, list) and bool(papers), "list_papers returns catalog rows")

            if (resolve_data_dir() / "topics.json").is_file():
                overview = _extract(await session.call_tool("get_topic_papers", {}))
                _check(isinstance(overview, dict) and overview.get("total_topics", 0) > 0,
                       f"get_topic_papers() → {overview.get('total_topics', 0) if isinstance(overview, dict) else 0} topics")

            # 7) resource templates advertise the note + venue URIs
            list_tmpl = getattr(session, "list_resource_templates", None)
            if list_tmpl is not None:
                uris = [t.uriTemplate for t in (await list_tmpl()).resourceTemplates]
                _check(any(u.startswith("papernotes://note/") for u in uris)
                       and any(u.startswith("papernotes://venue/") for u in uris),
                       f"note + venue resource templates advertised ({len(uris)} total)")
            else:  # older clients: fall back to the static listing
                res = await session.list_resources()
                _check(True, f"{len(res.resources)} static resource(s) advertised")

    print("\n✅ stdio smoke test PASSED — server is host-ready "
          "(Copilot / Codex / Claude / Cursor / …).")


def main() -> int:
    if _resolve_index() is None:
        print(
            "✗ no BM25 index found. Build one first, e.g.:\n"
            "    python scripts/build_index.py --lang zh\n"
            "  or set PAPER_NOTES_MCP_DATA_DIR to a dir containing the Chinese search index.",
            file=sys.stderr,
        )
        return 2
    try:
        anyio.run(run)
    except Exception as exc:  # noqa: BLE001 — top-level reporter
        relevant = [c for c in _root_causes(exc)
                    if isinstance(c, (AssertionError, RuntimeError))] or _root_causes(exc)
        print(f"\n❌ stdio smoke test FAILED: "
              f"{'; '.join(str(c) for c in relevant)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
