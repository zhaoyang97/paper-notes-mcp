"""Build a local MCP corpus or a separate corpus from approved release inputs."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

if __package__:
    from .export_release_notes import HEADINGS, checked_path, load_snapshot, read_snapshot_note
    from .release_corpus import (
        require_directory,
        require_label,
        require_regular,
        write_manifest,
    )
else:
    from export_release_notes import HEADINGS, checked_path, load_snapshot, read_snapshot_note
    from release_corpus import (
        require_directory,
        require_label,
        require_regular,
        write_manifest,
    )

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "src" / "paper_notes_mcp" / "data"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--release", action="store_true", help="Build only from explicitly approved inputs")
    p.add_argument("--source-version", help="Release corpus label (not a path)")
    p.add_argument("--release-snapshot", type=Path, help="Reviewed output of export_release_notes.py")
    p.add_argument("--lang", choices=["zh", "en", "all"])
    p.add_argument("--docs-root", type=Path, help="Parent directory for local build defaults")
    p.add_argument(
        "--zh-docs",
        type=Path,
        help="Explicit Chinese notes docs directory (e.g. a local Paper-Notes/docs checkout). "
             "Defaults to <docs-root>/paper_notes_private/docs.",
    )
    p.add_argument(
        "--en-docs",
        type=Path,
        help="Explicit English notes docs directory. Defaults to <docs-root>/paper_notes_en_private/docs.",
    )
    p.add_argument("--catalog-dir", type=Path, help="Directory of conference JSONL files")
    p.add_argument(
        "--topics-dir",
        type=Path,
        help="Directory of generated topic pages (defaults to <docs-root>/paper_notes_private/docs/topics when present)",
    )
    p.add_argument("--venues", default="", help="Comma-separated venue filter")
    p.add_argument("--include-stubs", action="store_true")
    p.add_argument("--no-markdown-copy", action="store_true")
    formats = p.add_mutually_exclusive_group()
    formats.add_argument("--format", choices=["sqlite", "gzip", "json"], default="sqlite")
    formats.add_argument("--no-gzip", action="store_const", const="json", dest="format")
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    if args.release:
        if not (args.release_snapshot and args.source_version and args.out):
            p.error("--release requires --release-snapshot, --source-version and --out")
        if (args.zh_docs or args.en_docs or args.docs_root or args.lang not in (None, "all")
                or args.no_markdown_copy or args.venues or args.include_stubs):
            p.error("--release only accepts reviewed snapshot note inputs and requires the complete bilingual snapshot")
        try:
            require_label(args.source_version, "source version")
        except ValueError as exc:
            p.error(str(exc))
        args.lang = "all"
    else:
        if args.source_version is not None or args.release_snapshot is not None:
            p.error("--source-version and --release-snapshot require --release")
        args.lang = args.lang or "zh"
        args.docs_root = args.docs_root or REPO_ROOT.parent
    if args.out is None and (args.venues or args.no_markdown_copy):
        p.error("--venues and --no-markdown-copy require a separate --out directory")
    return args


@dataclass
class Note:
    markdown: bytes
    rel_path: str
    conference: str
    area_from_path: str
    title: str
    summary: str
    keywords: list[str]
    arxiv_id: str
    content: str
    distinctions: list[str]


def iter_notes(src_docs: Path, lang: str, venues: set[str], include_stubs: bool):
    from paper_notes_mcp.services.note_files import read_note_body
    from paper_notes_mcp.vendored.config import SKIP_DIRS, SKIP_FILES
    from paper_notes_mcp.vendored.parser import parse_note

    for path in sorted(src_docs.glob("*/*/*.md")):
        venue, area, name = path.relative_to(src_docs).parts
        if (name in SKIP_FILES or venue in SKIP_DIRS or venue.startswith(".")
                or area.startswith(".") or (venues and venue not in venues)
                or not path.is_file() or not path.resolve().is_relative_to(src_docs)):
            continue
        parsed = parse_note(path)
        if not parsed.content.lstrip("\ufeff").strip():
            try:
                read_note_body(path)
            except (OSError, ValueError) as exc:
                raise ValueError(f"Cannot index {path}: {exc}") from exc
            raise ValueError(f"Cannot index {path}: note changed while reading")
        if parsed.is_stub and not include_stubs:
            continue
        markdown = path.read_bytes()
        raw_text = markdown.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        if raw_text != parsed.content:
            raise ValueError(f"Cannot index {path}: note changed while reading")
        yield note_from_metadata(lang, markdown, path.relative_to(src_docs).as_posix(), parsed)


def note_from_metadata(lang: str, markdown: bytes, relative: str, parsed) -> Note:
    from paper_notes_mcp.services.facets import extract_distinctions

    summary = parsed.summary
    keywords = parsed.keywords
    if lang == "en":
        match = re.search(r"^## (?:TL;DR|Summary)[ \t]*\n+(.*?)(?=^## |\Z)",
                          parsed.content, re.I | re.M | re.S)
        summary = match[1].strip() if match else summary
        match = re.search(r"^\*\*Keywords\*\*:[ \t]*(.+)$", parsed.content, re.I | re.M)
        keywords = [word.strip() for word in match[1].split(",") if word.strip()] if match else keywords
    venue, area, _ = relative.split("/")
    return Note(markdown, relative, venue, area, parsed.title, summary, keywords, parsed.arxiv_id,
                parsed.content, extract_distinctions(parsed.content))


def iter_release_notes(src_docs: Path, lang: str, records: dict[str, dict], mirror: Path):
    from paper_notes_mcp.services.note_sections import scan_sections
    from paper_notes_mcp.vendored.parser import parse_note

    for relative, entry in sorted(records.items()):
        markdown = read_snapshot_note(src_docs, entry)
        dst = mirror / relative
        dst.parent.mkdir(parents=True, exist_ok=True)
        with dst.open("xb") as stream:
            stream.write(markdown)
        parsed = parse_note(dst)
        raw_text = markdown.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        if raw_text != parsed.content or not markdown.decode("utf-8-sig").strip():
            raise ValueError(f"Cannot index verified release snapshot note: {lang}/{relative}")
        note = note_from_metadata(lang, markdown, relative, parsed)
        if entry["distribution"] == "excerpt":
            note.summary = next(text for heading, text in scan_sections(parsed.content) if heading in HEADINGS[lang][0])
            # The exporter writes only reviewed identifiers into the header.
            note.arxiv_id = entry.get("arxiv_id", "")
            note.keywords = []
            note.distinctions = []
        yield note


def build_one(
    lang: str,
    src_docs: Path,
    stage: Path,
    args: argparse.Namespace,
) -> tuple[set[str], dict[str, list[str]], dict[tuple[str, str], list[str]]]:
    from paper_notes_mcp.services.cjk_index import CJKSearchIndex
    from paper_notes_mcp.services.note_files import verify_markdown
    from paper_notes_mcp.services.note_service import normalize_arxiv_id
    from paper_notes_mcp.services.sqlite_index import write_index

    venues = {v.strip() for v in args.venues.split(",") if v.strip()}
    mirror = stage / f"notes_{lang}"
    copy_markdown = not args.no_markdown_copy
    distinctions_by_filepath: dict[str, list[str]] = {}
    distinctions_by_arxiv: dict[tuple[str, str], list[str]] = {}

    def notes():
        source_notes = (iter_release_notes(src_docs, lang, args.snapshot_records[lang], mirror)
                        if args.release else iter_notes(src_docs, lang, venues, args.include_stubs))
        for note in source_notes:
            if note.distinctions:
                distinctions_by_filepath[note.rel_path] = list(note.distinctions)
                if note.arxiv_id:
                    key = (note.conference.casefold(), normalize_arxiv_id(note.arxiv_id))
                    distinctions_by_arxiv[key] = list(note.distinctions)
            if copy_markdown and not args.release:
                dst = mirror / note.rel_path
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(note.markdown)
            yield note

    index = CJKSearchIndex()
    n = index._build_from_notes(notes())
    if not n:
        raise ValueError(f"No {lang} notes indexed from {src_docs}; check source and venue filters")
    stem = f"bm25_notes_{lang}"
    ext = {"sqlite": ".sqlite3", "gzip": ".json.gz", "json": ".json"}[args.format]
    output = stage / (stem + ext)
    if args.format == "sqlite":
        write_index(index, output, distinctions_by_filepath=distinctions_by_filepath)
    else:
        index.save(output)
    if copy_markdown:
        verify_markdown(mirror, (doc.filepath for doc in index.documents.values()))
    extra = "" if copy_markdown else ", index-only"
    if distinctions_by_filepath:
        extra += f", {len(distinctions_by_filepath)} with distinctions"
    print(f"{lang}: {n} notes → {output.name} ({output.stat().st_size / 2**20:.1f} MiB{extra})")
    return (
        {stem + ".sqlite3", stem + ".json.gz", stem + ".json", mirror.name},
        distinctions_by_filepath,
        distinctions_by_arxiv,
    )


def _link_or_copy(src: str | Path, dst: str | Path) -> str:
    try:
        os.link(src, dst)
        return str(dst)
    except OSError:
        return shutil.copy2(src, dst)


def _copy_unchanged(source: Path, target: Path, replaced: set[str]) -> None:
    names = [f"bm25_notes_{lang}{suffix}" for lang in ("zh", "en")
             for suffix in (".sqlite3", ".json.gz", ".json")]
    names += ["notes_zh", "notes_en", "papers_with_notes.jsonl", "topics.json",
              "bm25_classic.sqlite3", "bm25_classic.json.gz", "bm25_classic.json", "classic"]
    for name in names:
        src = source / name
        if name in replaced or not src.exists():
            continue
        dst = target / name
        if src.is_dir():
            shutil.copytree(src, dst, copy_function=_link_or_copy)
        else:
            _link_or_copy(src, dst)


def publish(
    out: Path,
    plan: list[tuple[str, Path]],
    catalog: Path | None,
    args: argparse.Namespace,
    topics_dir: Path | None = None,
) -> None:
    from paper_notes_mcp.services.corpus_layout import CURRENT, GENERATIONS, active_generation
    from paper_notes_mcp.services.paper_list import export_catalog
    from paper_notes_mcp.services.topic_service import export_topics

    lock = out / ".build-lock"
    try:
        lock.mkdir()
    except FileExistsError as exc:
        raise RuntimeError(f"A build is already active (or left its lock): {lock}") from exc
    generation = uuid4().hex
    stage = out / GENERATIONS / generation
    pointer = lock / "next"
    published = False
    try:
        previous = None if args.release else active_generation(out)
        if args.release and any(path != lock for path in out.iterdir()):
            raise ValueError("Release build requires a fresh output directory")
        if args.no_markdown_copy and (
            previous != out or any(out.glob("bm25_notes_*")) or any(out.glob("notes_*"))
        ):
            raise ValueError("--no-markdown-copy requires a fresh output directory")
        generations = out / GENERATIONS
        if generations.is_symlink():
            raise ValueError(f"Corpus generation directory must not be a symlink: {generations}")
        stage.mkdir(parents=True)
        replaced: set[str] = set()
        all_distinctions_by_filepath: dict[str, list[str]] = {}
        all_distinctions_by_arxiv: dict[tuple[str, str], list[str]] = {}
        for lang, source in plan:
            built_names, by_fp, by_arxiv = build_one(lang, source, stage, args)
            replaced.update(built_names)
            if lang == "zh" or not all_distinctions_by_filepath:
                all_distinctions_by_filepath.update(by_fp)
            for k, v in by_arxiv.items():
                all_distinctions_by_arxiv.setdefault(k, v)
        if catalog is not None and (args.catalog_dir or catalog.is_dir()):
            export_catalog(
                catalog,
                stage / "papers_with_notes.jsonl",
                distinctions_by_arxiv=all_distinctions_by_arxiv,
                distinctions_by_filepath=all_distinctions_by_filepath,
            )
            replaced.add("papers_with_notes.jsonl")
        if topics_dir is not None and (args.topics_dir or topics_dir.is_dir()):
            topic_count = export_topics(topics_dir, stage / "topics.json")
            replaced.add("topics.json")
            print(f"topics: {topic_count} topics → topics.json ({(stage / 'topics.json').stat().st_size / 2**10:.1f} KiB)")
        if previous is None:
            write_manifest(stage, args.source_version)
        else:
            _copy_unchanged(previous, stage, replaced)
        with pointer.open("w", encoding="ascii") as stream:
            stream.write(generation + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        pointer.replace(out / CURRENT)
        published = True
    finally:
        if not published and stage.exists():
            shutil.rmtree(stage)
        shutil.rmtree(lock)


def _approved_directory(path: Path) -> Path:
    resolved = checked_path(path)
    require_directory(resolved)
    private_names = {"paper_notes_private", "paper_notes_en_private"}
    if private_names.intersection(part.casefold() for part in (*path.parts, *resolved.parts)):
        raise ValueError(f"Private note directories are not release inputs: {path}")
    # The exporters only see explicit, link-free input trees. In particular,
    # a directory entry cannot redirect an otherwise approved root elsewhere.
    pending = [resolved]
    while pending:
        for entry in pending.pop().iterdir():
            if entry.name.casefold() in private_names:
                raise ValueError(f"Private note directories are not release inputs: {entry}")
            if not entry.is_symlink() and entry.is_dir():
                pending.append(entry)
            else:
                require_regular(entry)
    return resolved


def _build_release(args: argparse.Namespace) -> None:
    out = checked_path(args.out)
    if out.exists():
        raise ValueError(f"Release build requires a fresh output directory: {out}")
    snapshot = checked_path(args.release_snapshot)
    args.snapshot_records = load_snapshot(snapshot)
    if any(not records for records in args.snapshot_records.values()):
        raise ValueError("Release snapshot needs at least one approved note in each language")
    plan = [(lang, snapshot / f"notes_{lang}") for lang in ("zh", "en")]
    catalog = _approved_directory(args.catalog_dir) if args.catalog_dir is not None else None
    topics = _approved_directory(args.topics_dir) if args.topics_dir is not None else None
    if any(out.is_relative_to(source) for source in (snapshot, catalog, topics) if source is not None):
        raise ValueError(f"Output directory must be outside release inputs: {out}")
    out.mkdir(parents=True, exist_ok=False)
    publish(out, plan, catalog, args, topics_dir=topics)


def main() -> None:
    sys.path.insert(0, str(REPO_ROOT / "src"))

    args = parse_args()
    if args.release:
        _build_release(args)
        return
    out = (args.out or DATA_DIR).resolve()
    langs = ("zh", "en") if args.lang == "all" else (args.lang,)
    explicit_sources = {"zh": args.zh_docs, "en": args.en_docs}
    plan = [
        (
            lang,
            (explicit_sources[lang] or (args.docs_root / name / "docs")).resolve(),
        )
        for lang, name in (("zh", "paper_notes_private"), ("en", "paper_notes_en_private"))
        if lang in langs
    ]
    catalog = (args.catalog_dir or args.docs_root / "papers-with-notes-src" / "data").resolve()
    default_topics = (
        (args.zh_docs / "topics")
        if args.zh_docs is not None
        else (args.docs_root / "paper_notes_private" / "docs" / "topics")
    )
    topics_dir = (args.topics_dir or default_topics).resolve()
    public = [(parent / name).resolve() for parent in (REPO_ROOT.parent, args.docs_root)
              for name in ("paper_notes", "paper_notes_en")]
    if any(out.is_relative_to(root) for root in public):
        raise ValueError(f"Public note snapshots are not build outputs: {out}")
    for lang, source in plan:
        if explicit_sources[lang] is None and any(source.is_relative_to(root) for root in public):
            raise ValueError(f"Public note snapshots are not implicit build inputs: {source}")
    for _, source in plan:
        if not source.is_dir():
            raise FileNotFoundError(f"Note source directory is missing: {source}")
        if out.is_relative_to(source):
            raise ValueError(f"Output directory must be outside the notes: {out}")
    out.mkdir(parents=True, exist_ok=True)
    publish(out, plan, catalog, args, topics_dir=topics_dir)


if __name__ == "__main__":
    main()
