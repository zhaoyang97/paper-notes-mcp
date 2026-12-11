"""Install a code wheel and a local corpus, then speak MCP over real stdio."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from itertools import islice
from pathlib import Path

TOOLS = {"search_notes", "get_note", "find_similar", "list_papers", "get_paper_meta", "get_topic_papers"}


def require(condition, label: str) -> None:
    if not condition:
        raise RuntimeError(label)


def result_value(result):
    require(not result.isError, "MCP tool returned an error")
    value = result.structuredContent
    if value is not None:
        return value["result"] if set(value) == {"result"} else value
    return json.loads(result.content[0].text)


async def stdio_smoke(cli: str, version: str) -> None:
    import anyio
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    from paper_notes_mcp.registry import get_note_service, resolve_data_dir

    def documents(lang):
        return get_note_service(lang).engine.index.documents.values()

    params = StdioServerParameters(command=cli, env=dict(os.environ))
    with anyio.fail_after(120):
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                init = await session.initialize()
                require(init.serverInfo.name == "paper-notes" and init.serverInfo.version == version,
                        "Unexpected MCP server name or version")
                require(TOOLS <= {tool.name for tool in (await session.list_tools()).tools},
                        "Missing MCP tools")
                uris = {t.uriTemplate for t in (await session.list_resource_templates()).resourceTemplates}
                require("papernotes://note/{venue}/{area}/{slug}" in uris, "Missing note resource")

                # Derive probes from the installed indexes; no assumptions about an approved
                # title, conference, distinction, or fixture-specific values.
                for lang, base in (("zh", "https://papernotes.org/"), ("en", "https://en.papernotes.org/")):
                    hits = []
                    for doc in islice(documents(lang), 10):
                        hits = result_value(await session.call_tool("search_notes", {
                            "query": doc.title, "venue": doc.venue, "lang": lang, "top_k": 1,
                        }))
                        if hits:
                            break
                    require(hits, f"No stdio search hits for {lang}")
                    hit = hits[0]
                    require(hit["language_actual"] == lang and hit["source_url"].startswith(base),
                            f"Unexpected hit language or citation for {lang}")
                    note = result_value(await session.call_tool("get_note", {"id": hit["id"], "lang": lang}))
                    require(note["title"] == hit["title"] and note["sections"]
                            and note["language_actual"] == lang
                            and note["source_url"] == hit["source_url"], f"Note did not round-trip for {lang}")
                    require(not note.get("missing_sections"), "Unfiltered note reported missing sections")
                    absent = "__papernotes_smoke_unavailable_section__"
                    partial = result_value(await session.call_tool("get_note", {
                        "id": hit["id"], "lang": lang, "sections": [next(iter(note["sections"])), absent],
                    }))
                    require(partial.get("missing_sections") == [absent] and partial.get("notice")
                            and partial["sections"] and partial["source_url"] == hit["source_url"],
                            f"Missing section did not preserve the website citation for {lang}")

                if (resolve_data_dir() / "papers_with_notes.jsonl").is_file():
                    require(result_value(await session.call_tool("list_papers", {"top_k": 1})),
                            "Installed catalog returned no rows")
                if (resolve_data_dir() / "topics.json").is_file():
                    overview = result_value(await session.call_tool("get_topic_papers", {}))
                    require(overview["total_topics"] > 0, "Installed topic data returned no topics")


def installed_smoke(wheel: Path, archive: Path, digest: str, version: str) -> None:
    wheel, archive = wheel.resolve(strict=True), archive.resolve(strict=True)
    script = Path(__file__).resolve()
    with tempfile.TemporaryDirectory(prefix="papernotes-wheel-smoke-") as temp:
        work = Path(temp)
        env = {key: value for key, value in os.environ.items()
               if not key.startswith(("PYTHON", "PAPER_NOTES_")) and key not in {"GH_TOKEN", "GITHUB_TOKEN"}}
        env["PYTHONUTF8"] = "1"

        def run(*command: str | Path) -> None:
            subprocess.run(command, cwd=work, env=env, check=True, timeout=600)

        venv = work / "venv"
        run(sys.executable, "-I", "-m", "venv", venv)
        bindir = venv / ("Scripts" if os.name == "nt" else "bin")
        suffix = ".exe" if os.name == "nt" else ""
        python = bindir / f"python{suffix}"
        cli = bindir / f"papernotes-mcp{suffix}"
        run(python, "-I", "-m", "pip", "install", "--disable-pip-version-check", wheel)
        env["PAPER_NOTES_MCP_DATA_DIR"] = str(work / "corpus")
        run(cli, "--download-data", "--corpus-url", archive.as_uri(), "--corpus-sha256", digest)
        run(cli, "--check-data")
        run(python, "-I", script, "--stdio", cli, "--version", version)


def fixture_smoke(wheel: Path | None = None) -> None:
    from hashlib import sha256

    from paper_notes_mcp import __version__

    repo = Path(__file__).resolve().parents[1]
    fixtures = repo / "tests" / "fixtures"
    with tempfile.TemporaryDirectory(prefix="papernotes-fixture-") as temp:
        work = Path(temp)

        def run(*command: str | Path) -> None:
            subprocess.run([sys.executable, "-X", "utf8", *command], cwd=work, check=True, timeout=600)

        tag = f"v{__version__}"
        roots = {"zh": fixtures / "notes", "en": fixtures / "release_en"}
        review = {
            "schema_version": 1,
            "deployments": {"zh": "fixture-zh-v1", "en": "fixture-en-v1"},
            "notes": [
                {
                    "language": lang,
                    "conference": path.relative_to(roots[lang]).parts[0],
                    "note_id": path.stem,
                    "path": path.relative_to(roots[lang]).as_posix(),
                    "source_url": f"{base}/{path.relative_to(roots[lang]).with_suffix('').as_posix()}/",
                    "sha256": sha256(path.read_bytes()).hexdigest(),
                    **({"distribution": "full"} if lang == "zh" else {}),
                }
                for lang, base in (("zh", "https://papernotes.org"), ("en", "https://en.papernotes.org"))
                for path in sorted(roots[lang].glob("*/*/*.md"))
            ],
        }
        review_path = work / "review.json"
        review_path.write_text(json.dumps(review), encoding="utf-8")
        for lang in ("zh", "en"):
            shutil.copytree(roots[lang], work / f"deployed-{lang}")
        run(repo / "scripts/export_release_notes.py", "--deployed-zh", work / "deployed-zh",
            "--deployed-en", work / "deployed-en", "--review", review_path, "--output", work / "snapshot")
        run(repo / "scripts/build_index.py", "--release", "--release-snapshot", work / "snapshot",
            "--source-version", "fixture", "--out", work / "corpus")
        run(repo / "scripts/pack_corpus.py", "--corpus-dir", work / "corpus",
            "--out-dir", work / "corpus-dist", "--tag", tag)
        if wheel is None:
            run("-m", "build", "--wheel", "--outdir", work / "code-dist", repo)
            wheel, = (work / "code-dist").glob("*.whl")
        archive = work / "corpus-dist" / f"paper-notes-corpus-{tag}.tar.gz"
        installed_smoke(wheel, archive, sha256(archive.read_bytes()).hexdigest(), __version__)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", action="store_true", help="Build and smoke-test only bundled fixtures")
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--version")
    parser.add_argument("--stdio", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.stdio:
        import anyio

        anyio.run(stdio_smoke, args.stdio, args.version)
    elif args.fixture:
        if args.archive or args.sha256 or args.version:
            parser.error("--fixture accepts only an optional --wheel override")
        fixture_smoke(args.wheel)
    else:
        if not (args.wheel and args.archive and args.sha256 and args.version):
            parser.error("--wheel, --archive, --sha256 and --version are required")
        installed_smoke(args.wheel, args.archive, args.sha256, args.version)


if __name__ == "__main__":
    main()
