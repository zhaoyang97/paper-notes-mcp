"""Headless stdio smoke test as a pytest case — the CI, unattended counterpart
of ``scripts/smoke_stdio.py``.

It spawns the server exactly like a real MCP host (Copilot / Codex / Claude all
speak this same stdio JSON-RPC), but points it at the tiny fixture index built
by ``conftest`` so it runs fully self-contained with no network and no
pre-built corpus.
"""

from __future__ import annotations

import json
import os
import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from paper_notes_mcp import __version__

EXPECTED_TOOLS = {
    "search_notes",
    "get_note",
    "find_similar",
    "list_papers",
    "get_paper_meta",
    "get_topic_papers",
}


def _extract(result):
    assert not result.isError, result.content
    sc = getattr(result, "structuredContent", None)
    if sc is not None:
        if isinstance(sc, dict) and set(sc.keys()) == {"result"}:
            return sc["result"]
        return sc
    texts = [c.text for c in result.content if getattr(c, "type", None) == "text"]
    return json.loads(texts[0]) if texts else None


@pytest.mark.asyncio
async def test_stdio_host_handshake_and_tool_calls(fixture_data_dir):
    """A real host would do exactly this: spawn, initialize, list, call."""
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "paper_notes_mcp"],
        env={**os.environ, "PAPER_NOTES_MCP_DATA_DIR":
             os.environ.get("PAPER_NOTES_MCP_SMOKE_CORPUS", str(fixture_data_dir))},
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            reply = await session.initialize()
            assert reply.serverInfo.version == __version__
            assert reply.instructions and "AI conference paper notes" in reply.instructions

            # every documented tool is registered
            tools = {t.name for t in (await session.list_tools()).tools}
            assert EXPECTED_TOOLS <= tools, f"missing tools: {EXPECTED_TOOLS - tools}"

            # search returns ranked hits that each carry a citation URL
            hits = _extract(await session.call_tool(
                "search_notes", {"query": "gui agent", "top_k": 3}))
            assert isinstance(hits, list) and hits
            assert hits[0]["source_url"].startswith("https://papernotes.org/")

            hit = hits[0]
            assert hit["language_actual"] == "zh"
            note = _extract(await session.call_tool("get_note", {
                "id": hit["id"], "lang": hit["language_actual"],
            }))
            assert note["title"] == hit["title"]
            assert note["sections"]

            related = _extract(await session.call_tool("find_similar", {
                "id": hit["id"], "lang": hit["language_actual"], "top_k": 3,
            }))
            assert related and all(item["id"] != hit["id"] for item in related)

            english = _extract(await session.call_tool("search_notes", {
                "query": "gui agent", "lang": "en", "top_k": 1,
            }))[0]
            assert english["language_actual"] == (
                "en" if os.environ.get("PAPER_NOTES_MCP_SMOKE_CORPUS") else "zh"
            )
            note_en = _extract(await session.call_tool("get_note", {
                "id": english["id"], "lang": english["language_actual"],
            }))
            assert note_en["sections"]
            assert note_en["source_url"].startswith("https://papernotes.org/")

            rows = _extract(await session.call_tool("list_papers", {"has_code": True}))
            assert rows[0]["code_url"] == "https://example.org/code"
            meta = _extract(await session.call_tool("get_paper_meta", {"arxiv_id": rows[0]["arxiv_id"]}))
            assert meta["code_url"] == rows[0]["code_url"]

            if not os.environ.get("PAPER_NOTES_MCP_SMOKE_CORPUS"):
                overview = _extract(await session.call_tool("get_topic_papers", {}))
                assert overview["mode"] == "overview" and overview["total_topics"] >= 1
                topic = _extract(await session.call_tool("get_topic_papers", {"topic": "llm_agent", "top_k": 5}))
                assert topic["mode"] == "topic" and topic["papers"]
