"""FastMCP server entry point.

The instance ``mcp`` is exposed at module level so external code (tests,
embedding in a larger host) can introspect registered tools and resources.

Run locally with::

    python -m paper_notes_mcp

Both ``paper-notes-mcp`` (CLI entry point) and ``python -m paper_notes_mcp``
invoke :func:`main` below, which boots the stdio transport.
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from . import __version__, resources, tools

_INSTRUCTIONS = (
    "Local offline knowledge base of curated AI conference paper notes, "
    "conference catalogs, and cross-conference Top-100 topic reading lists "
    "(CVPR, ICCV, ECCV, NeurIPS, ICML, ICLR, ACL, AAAI, etc.). "
    "Use this server first whenever the user asks to find, filter, summarize, "
    "compare, or recommend AI research papers, inspect structured paper notes "
    "(summary, method, experiments, limitations), browse top papers by topic, "
    "or look up venue/code links by arXiv ID — instead of scraping conference "
    "websites or running ad-hoc web searches."
)

# Server name reaches every host's UI as the "namespace" for these tools.
# We use the short form ``paper-notes``.
mcp = FastMCP("paper-notes", instructions=_INSTRUCTIONS)
mcp._mcp_server.version = __version__

tools.register_all(mcp)
resources.register_all(mcp)


def main(argv: list[str] | None = None) -> None:
    """Run the MCP server over stdio.

    Accepts ``--version`` / ``--help`` so users (and the install docs) can
    verify a working install without hanging on the stdio JSON-RPC loop.
    Unrecognised arguments are ignored, so MCP hosts may append their own
    transport flags harmlessly.
    """
    import argparse
    from sqlite3 import DatabaseError

    parser = argparse.ArgumentParser(
        prog="papernotes-mcp",
        description=(
            "Local MCP server for curated AI conference paper notes "
            "(BM25 search + structured retrieval + similarity) over stdio."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--check-data", action="store_true",
                         help="Verify installed note indexes and Markdown mirrors.")
    actions.add_argument(
        "--download-data",
        action="store_true",
        help="Download and verify the prebuilt corpus from GitHub Releases into the local cache.",
    )
    actions.add_argument(
        "--prune-data", action="store_true",
        help="Preview cleanup of inactive generations. Stop MCP servers and packaging tasks first.",
    )
    parser.add_argument("--offline", action="store_true",
                        help="Confirm that all MCP servers and corpus packaging tasks have stopped.")
    parser.add_argument("--apply", action="store_true",
                        help="Delete the inactive generations selected by --prune-data.")
    parser.add_argument("--keep-generations", type=int, default=None,
                        help="Inactive generations to keep, newest first (default: 2, plus current).")
    parser.add_argument(
        "--data-dir",
        help="Corpus directory (defaults to $PAPER_NOTES_MCP_DATA_DIR or the user cache).",
    )
    parser.add_argument(
        "--corpus-tag",
        help="Specific GitHub Release tag to download with --download-data (defaults to latest corpus release).",
    )
    parser.add_argument(
        "--corpus-url",
        help="Direct URL to a corpus .tar.gz archive for --download-data (requires --corpus-sha256).",
    )
    parser.add_argument(
        "--corpus-repo",
        default="zhaoyang97/paper-notes-mcp",
        help="GitHub repository (owner/name) hosting corpus releases.",
    )
    parser.add_argument(
        "--corpus-sha256",
        help="Expected SHA-256 hex digest (required for --corpus-url; release sidecars remain mandatory).",
    )
    args, _ = parser.parse_known_args(argv)
    if not args.prune_data and (args.offline or args.apply or args.keep_generations is not None):
        parser.error("--offline, --apply and --keep-generations require --prune-data")
    if args.prune_data and not args.offline:
        parser.error("Stop all MCP servers and corpus packaging tasks before using --prune-data --offline")
    if args.download_data or args.prune_data:
        import os
        from pathlib import Path

        from .services.corpus_layout import default_corpus_dir

        configured_path = args.data_dir or os.environ.get("PAPER_NOTES_MCP_DATA_DIR")
        target = Path(configured_path) if configured_path else default_corpus_dir()
    if args.prune_data:
        from .services.corpus_layout import prune_generations

        try:
            removed = prune_generations(
                target, offline=args.offline, apply=args.apply,
                keep=args.keep_generations if args.keep_generations is not None else 2,
            )
        except (OSError, ValueError, RuntimeError) as exc:
            parser.exit(1, f"Corpus prune failed: {exc}\n")
        print(f"{'Removed' if args.apply else 'Would remove'} {len(removed)} inactive corpus generations.")
        for path in removed:
            print(path)
        return
    if args.download_data:
        from tarfile import TarError

        from .services.corpus_download import download_corpus

        try:
            result = download_corpus(
                target,
                repo=args.corpus_repo,
                tag=args.corpus_tag,
                url=args.corpus_url,
                expected_sha256=args.corpus_sha256,
            )
        except (OSError, ValueError, RuntimeError, DatabaseError, KeyError, TypeError, EOFError, TarError) as exc:
            parser.exit(1, f"Corpus download failed: {exc}\n")
        summary = ", ".join(result["verified"])
        tag_note = f" ({result['release_tag']})" if result["release_tag"] else ""
        status = "Corpus already installed" if result["reused"] else "Corpus installed"
        print(f"{status}{tag_note} in {result['target_dir']}: {summary}")
        return
    if args.check_data:
        from pathlib import Path

        from .registry import resolve_data_dir
        from .services.corpus_layout import active_generation
        from .services.corpus_validation import validate_corpus

        try:
            path = active_generation(Path(args.data_dir).expanduser().resolve()) if args.data_dir else resolve_data_dir()
            verified = validate_corpus(path)
        except (OSError, ValueError, RuntimeError, DatabaseError, KeyError, TypeError, EOFError) as exc:
            parser.exit(1, f"Corpus check failed: {exc}\n")
        print("Corpus ready: " + ", ".join(verified))
        return
    mcp.run()


if __name__ == "__main__":  # pragma: no cover
    main()
