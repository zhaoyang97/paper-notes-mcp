"""Guard the single-source version invariant.

``pyproject.toml`` declares a *dynamic* version that hatchling reads from
``paper_notes_mcp.__init__.__version__``. This test fails loudly if the
installed distribution metadata ever drifts from the runtime constant — the
exact failure mode the dynamic-version setup is meant to prevent.
"""

from __future__ import annotations

import json
from importlib.metadata import version
from pathlib import Path

import paper_notes_mcp


def test_runtime_version_matches_distribution_metadata():
    assert paper_notes_mcp.__version__ == version("papernotes-mcp")


def test_server_json_matches_runtime_version():
    server_json = Path(__file__).resolve().parents[1] / "server.json"
    if not server_json.is_file():
        return
    data = json.loads(server_json.read_text(encoding="utf-8"))
    assert 0 < len(data["description"]) <= 100
    assert data["version"] == paper_notes_mcp.__version__
    assert data["packages"][0]["version"] == paper_notes_mcp.__version__
    assert data["packages"][0]["identifier"] == "papernotes-mcp"
    readme = server_json.with_name("README.md").read_text(encoding="utf-8")
    assert f'<!-- mcp-name: {data["name"]} -->' in readme.splitlines()
