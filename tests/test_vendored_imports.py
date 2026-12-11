"""Static-import sanity: nothing under ``src/paper_notes_mcp/`` may import
the parent ``paper_notes`` package (except via the ``vendored/`` subtree).
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

PKG_ROOT = Path(__file__).resolve().parent.parent / "src" / "paper_notes_mcp"


def _python_files():
    for p in PKG_ROOT.rglob("*.py"):
        if "__pycache__" in p.parts:
            continue
        yield p


def _forbidden_imports(tree: ast.Module) -> list[str]:
    bad: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name == "paper_notes" or a.name.startswith("paper_notes."):
                    bad.append(a.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module and (
                node.module == "paper_notes" or node.module.startswith("paper_notes.")
            ):
                # Allow `from paper_notes_mcp....` — that's our own package.
                if not node.module.startswith("paper_notes_mcp"):
                    bad.append(node.module)
    return bad


@pytest.mark.parametrize("py_path", list(_python_files()), ids=lambda p: str(p.relative_to(PKG_ROOT)))
def test_no_parent_repo_imports(py_path: Path):
    """Reject any ``import paper_notes`` or ``from paper_notes ...`` outside
    the explicitly-sanctioned ``vendored/`` namespace."""
    if "vendored" in py_path.parts:
        pytest.skip("vendored modules are allowed to mirror upstream paths")

    tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
    bad = _forbidden_imports(tree)
    assert not bad, (
        f"{py_path.relative_to(PKG_ROOT)} imports forbidden parent-repo module(s): {bad}. "
        "Route the call through paper_notes_mcp.vendored.*"
    )
