"""Export only reviewed notes from explicitly supplied, fixed deployed snapshots."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

if __package__:
    from .release_corpus import (
        read_json,
        read_regular_bytes,
        require_directory,
        require_label,
        require_regular,
        require_sha256,
    )
else:
    from release_corpus import (
        read_json,
        read_regular_bytes,
        require_directory,
        require_label,
        require_regular,
        require_sha256,
    )

REPO_ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "release-notes-manifest.json"
LANGUAGES = ("zh", "en")
PROTECTED_ROOTS = {"paper_notes", "paper_notes_en", "paper_notes_private", "paper_notes_en_private"}
HEADINGS = {
    "zh": (("一句话总结",), ("研究背景与动机", "背景与动机", "研究背景")),
    "en": (("TL;DR", "Summary"), ("Background & Motivation", "Background and Motivation", "Research Background", "Background")),
}
ARXIV_ID = re.compile(r"[0-9]{4}\.[0-9]{4,5}")
_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*)|$)")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_GENERATED = re.compile(r"\s*<!-- (RELATED|AWESOME):(START|END) -->\s*")
_COMMENT = re.compile(r"^ {0,3}<!--(?:(?!--|[<>]).)*-->[ \t]*$")
_BACKGROUND_SUBHEADING = re.compile(r"^###[ \t]+[^#<>\s][^<>]*$")
_BODY_SECTIONS = {
    "method", "methodology", "methods", "key experimental results", "experiments", "results",
    "highlights & insights", "limitations & future work", "related work", "related work & insights",
    "related papers", "rating", "方法详解", "实验关键数据", "亮点", "亮点与洞察", "局限与展望",
    "相关工作与启发", "相关论文", "评分",
}
_METADATA = re.compile(
    r"(?im)^\s*(?:\*\*|__)?(?:keywords|关键词|arxiv|openreview|paper|code|conference|area|会议|领域|论文|代码)"
    r"(?:\*\*|__)?\s*[:：]"
)
_NON_PROSE = re.compile(r"(?m)^\s*(?:[=-]{2,}\s*$|#{1,6}(?:\s|$)|[`~]{3,}|<[^>]+>|\[[^]]+\]:)")


def checked_path(path: Path, *, protected: bool = True) -> Path:
    """Reject linked path components, except for standard macOS temp aliases."""
    path = path.absolute()
    if ".." in path.parts:
        raise ValueError(f"Parent traversal is not a release path: {path}")
    if sys.platform == "darwin" and path.parts[1:2] in {("tmp",), ("var",)}:
        path = Path("/private", *path.parts[1:])
    if any(part.is_symlink() for part in (path, *path.parents)):
        raise ValueError(f"Release path has a filesystem link: {path}")
    if protected and PROTECTED_ROOTS.intersection(part.casefold() for part in path.parts):
        raise ValueError(f"Working note repositories are not release paths: {path}")
    return path


def _note_path(value: str, conference: str | None = None) -> tuple[str, str, str]:
    if not isinstance(value, str):
        raise ValueError("Invalid review note path")
    parts = value.split("/")
    if (len(parts) != 3 or not parts[2].endswith(".md")
            or parts[2].casefold() in {"index.md", "area_index.md", "todo.md"}
            or (conference is not None and parts[0] != conference)):
        raise ValueError(f"Invalid conference note path: {value}")
    for component in (parts[0], parts[1], parts[2][:-3]):
        require_label(component, "conference, area or note slug")
        if component.endswith("."):
            raise ValueError(f"Invalid conference note path: {value}")
    return parts[0], parts[1], parts[2]


def _deployments(value) -> dict[str, str]:
    if not isinstance(value, dict) or set(value) != set(LANGUAGES):
        raise ValueError("Provide one fixed deployment label per language (zh and en)")
    for lang in LANGUAGES:
        require_label(value[lang], f"{lang} deployment label")
    return value


def _validate_entries(notes: list) -> list[dict]:
    from paper_notes_mcp.services.source_url import url_from_filepath

    identities = set()
    paths: dict[tuple[str, str], str] = {}
    seen_files: set[tuple[str, str]] = set()
    arxiv_ids = {}
    arxiv_owners = {}
    entries = []
    required = {"language", "conference", "note_id", "path", "source_url", "sha256"}
    for entry in notes:
        if (not isinstance(entry, dict) or not required <= entry.keys()
                or entry.keys() - (required | {"distribution", "arxiv_id"})):
            raise ValueError("Invalid review entry fields")
        lang, conference, identity, path = (entry[key] for key in ("language", "conference", "note_id", "path"))
        if lang not in LANGUAGES:
            raise ValueError("Invalid review language")
        require_label(conference, "conference")
        require_label(identity, "note identity")
        parts = _note_path(path, conference)
        require_sha256(entry["sha256"])
        if entry["source_url"] != url_from_filepath(path, lang=lang):
            raise ValueError(f"Reviewed source URL is not the canonical {lang} URL for {path}")
        distribution = entry.get("distribution", "excerpt")
        if distribution not in ("full", "excerpt"):
            raise ValueError(f"Invalid distribution rule for {lang}/{path}")
        key = (conference.casefold(), identity.casefold())
        if (lang, *key) in identities:
            raise ValueError(f"Conflicting reviewed identity: {lang}/{conference}/{identity}")
        identities.add((lang, *key))
        for depth in (1, 2, 3):
            prefix = "/".join(parts[:depth])
            path_key = (lang, prefix.casefold())
            existing = paths.setdefault(path_key, prefix)
            if existing != prefix or (depth == 3 and path_key in seen_files):
                raise ValueError(f"Conflicting reviewed path: {lang}/{path}")
        seen_files.add((lang, path.casefold()))
        if "arxiv_id" in entry:
            arxiv_id = entry["arxiv_id"]
            if not isinstance(arxiv_id, str) or not ARXIV_ID.fullmatch(arxiv_id):
                raise ValueError(f"Invalid reviewed arXiv identifier for {lang}/{path}")
            arxiv_owner = (conference.casefold(), arxiv_id)
            if (arxiv_ids.setdefault(key, arxiv_id) != arxiv_id
                    or arxiv_owners.setdefault(arxiv_owner, key) != key):
                raise ValueError(f"Conflicting arXiv identity for {conference}/{identity}")
        entries.append({**entry, "distribution": distribution})
    return sorted(entries, key=lambda e: (e["language"], e["path"]))


def _load_review(path: Path) -> tuple[dict[str, str], list[dict]]:
    review = read_json(path)
    if (not isinstance(review, dict) or set(review) != {"schema_version", "deployments", "notes"}
            or type(review["schema_version"]) is not int or review["schema_version"] != 1
            or not isinstance(review["notes"], list) or not review["notes"]):
        raise ValueError("Invalid release review manifest")
    return _deployments(review["deployments"]), _validate_entries(review["notes"])


def _strip_frontmatter(text: str) -> str:
    text = text.lstrip("\n")
    lines = text.split("\n")
    if lines[0].strip() == "---":
        for i, line in enumerate(lines[1:], 1):
            if line in {"---", "..."}:
                return "\n".join(lines[i + 1:]).lstrip("\n")
        raise ValueError("unclosed frontmatter")
    return text


def _excerpt(markdown: bytes, entry: dict) -> bytes:
    from paper_notes_mcp.services.note_sections import scan_sections

    body = _strip_frontmatter(markdown.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n"))
    lines = body.splitlines()
    while lines and (not lines[0].strip() or (_COMMENT.fullmatch(lines[0]) and not _GENERATED.fullmatch(lines[0]))):
        lines.pop(0)
    lines = lines or [""]
    title = re.fullmatch(r"# (\S.*)", lines[0])
    if not title or "<!--" in lines[0]:
        raise ValueError("expected a leading level-one title")

    groups = HEADINGS[entry["language"]]
    allowed = set().union(*groups)
    seen: set[str] = set()
    cleaned = [lines[0]]
    fence = None
    generated = None
    section = ""
    for line in lines[1:]:
        if fence:
            closing = _FENCE.fullmatch(line)
            if closing and closing[1][0] == fence[0] and len(closing[1]) >= len(fence) and not closing[2].strip():
                fence = None
            cleaned.append(line)
            continue
        marker = _GENERATED.fullmatch(line)
        if marker:
            if marker[2] == "START" and generated is None:
                generated = marker[1]
            elif marker[2] == "END" and generated == marker[1]:
                generated = None
                cleaned.append("")
            else:
                raise ValueError("unbalanced site-generated block")
            continue
        if generated is not None:
            continue
        opening = _FENCE.fullmatch(line)
        if opening and (opening[1][0] == "~" or "`" not in opening[2]):
            if section in allowed:
                raise ValueError("fence inside an excerpt section")
            fence = opening[1]
        else:
            # A matching raw line inside a comment or HTML block is not a
            # real top-level heading. Do not infer the meaning of raw HTML.
            if section not in allowed and _COMMENT.fullmatch(line):
                cleaned.append("")
                continue
            if line.lstrip().startswith("<") or "<!--" in line or "-->" in line:
                raise ValueError("ambiguous HTML block")
            heading = _HEADING.fullmatch(line)
            if heading:
                level = len(heading[1])
                label = re.sub(r"[ \t]+#+[ \t]*$", "", heading[2] or "").strip()
                background_subheading = (
                    level == 3 and section in groups[1] and _BACKGROUND_SUBHEADING.fullmatch(line)
                    and label not in groups[0] and label.casefold() not in _BODY_SECTIONS
                )
                if (level == 1 or (level != 2 and label in allowed and not background_subheading)
                        or (level != 2 and section in allowed and not background_subheading)
                        or (label in allowed and line.startswith(" "))):
                    raise ValueError("unexpected heading level")
                if level == 2:
                    if not label or (label in allowed and label in seen):
                        raise ValueError("empty or duplicate section heading")
                    seen.add(label)
                    section = label
        cleaned.append(line)
    if fence or generated:
        raise ValueError("unclosed fence or site-generated block")

    chunks = [f"# {title[1].strip()}"]
    if arxiv_id := entry.get("arxiv_id"):
        chunks.append(f"**arXiv**: [{arxiv_id}](https://arxiv.org/abs/{arxiv_id})")
    sections = scan_sections("\n".join(cleaned))
    for i, group in enumerate(groups):
        matches = [(heading, text.strip()) for heading, text in sections if heading in group]
        if len(matches) != 1 or not matches[0][1]:
            raise ValueError("missing, empty or duplicate excerpt section")
        heading, text = matches[0]
        # A plain H3 can organize background prose. It cannot change which
        # top-level sections are distributed or bypass the prose checks.
        prose = text if i == 0 else "\n".join(
            "" if _BACKGROUND_SUBHEADING.fullmatch(line) else line for line in text.splitlines()
        )
        if (not prose.strip() or _METADATA.search(prose) or _NON_PROSE.search(prose)
                or (i == 0 and "\n" in text)):
            raise ValueError("non-prose content in excerpt section")
        chunks.append(f"## {heading}\n\n{text}")
    return ("\n\n".join(chunks) + "\n").encode("utf-8")


def read_snapshot_note(root: Path, entry: dict) -> bytes:
    """Verify the consumed bytes and reject excess content in excerpts."""
    relative, lang = entry["path"], entry["language"]
    raw = read_regular_bytes(checked_path(root / relative))
    if hashlib.sha256(raw).hexdigest() != entry["export_sha256"]:
        raise ValueError(f"Release snapshot SHA-256 mismatch: {lang}/{relative}")
    if entry["distribution"] == "excerpt" and _excerpt(raw, entry) != raw:
        raise ValueError(f"Release snapshot excerpt is not in canonical form: {lang}/{relative}")
    return raw


def export_release_notes(deployed_zh: Path, deployed_en: Path, review: Path, output: Path) -> dict:
    roots = {"zh": checked_path(deployed_zh), "en": checked_path(deployed_en)}
    review = checked_path(review, protected=False)
    output = checked_path(output)
    for root in roots.values():
        require_directory(root)
    zh, en = roots.values()
    if zh.is_relative_to(en) or en.is_relative_to(zh):
        raise ValueError("Deployed language inputs must be separate trees")
    if any(output.is_relative_to(root) for root in roots.values()):
        raise ValueError("Output must be outside deployed inputs")
    deployments, entries = _load_review(review)
    if output.exists():
        raise ValueError("Use a fresh release snapshot output directory")
    output.mkdir(parents=True, exist_ok=False)
    try:
        for lang in LANGUAGES:
            (output / f"notes_{lang}").mkdir()
        notes, skipped = [], []
        for entry in entries:
            lang, path = entry["language"], entry["path"]
            source = checked_path(roots[lang] / path)
            raw = read_regular_bytes(source)
            if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
                raise ValueError(f"Deployed note SHA-256 mismatch: {lang}/{path}")
            if entry["distribution"] == "excerpt":
                try:
                    raw = _excerpt(raw, entry)
                except ValueError as exc:
                    reason = "invalid UTF-8" if isinstance(exc, UnicodeDecodeError) else str(exc)
                    skipped.append({**entry, "reason": reason})
                    continue
            elif not raw.decode("utf-8-sig").strip():
                raise ValueError(f"Empty full note: {lang}/{path}")
            relative = f"notes_{lang}/{path}"
            dest = output / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as stream:
                stream.write(raw)
            notes.append({**entry, "export_sha256": hashlib.sha256(raw).hexdigest()})
        manifest = {"schema_version": 1, "deployments": deployments, "notes": notes, "skipped": skipped}
        with (output / MANIFEST).open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    except BaseException:
        shutil.rmtree(output)
        raise
    return manifest


def load_snapshot(root: Path) -> dict[str, dict[str, dict]]:
    """Check the snapshot schema and enumerate its exact, link-free file set."""
    require_directory(root)
    manifest = read_json(root / MANIFEST)
    if (not isinstance(manifest, dict) or set(manifest) != {"schema_version", "deployments", "notes", "skipped"}
            or type(manifest["schema_version"]) is not int or manifest["schema_version"] != 1
            or not isinstance(manifest["notes"], list) or not isinstance(manifest["skipped"], list)):
        raise ValueError("Invalid release snapshot manifest")
    _deployments(manifest["deployments"])
    if {p.name for p in root.iterdir()} != {MANIFEST, "notes_zh", "notes_en"}:
        raise ValueError("Release snapshot does not match the manifest file set")
    records: dict[str, dict[str, dict]] = {lang: {} for lang in LANGUAGES}
    review_entries = []
    for status, field in (("notes", "export_sha256"), ("skipped", "reason")):
        for entry in manifest[status]:
            if not isinstance(entry, dict) or not {field, "distribution"} <= entry.keys():
                raise ValueError("Invalid snapshot entry fields")
            review_entries.append({key: value for key, value in entry.items() if key != field})
    _validate_entries(review_entries)
    for entry in manifest["skipped"]:
        if entry["distribution"] != "excerpt" or not isinstance(entry["reason"], str) or not entry["reason"]:
            raise ValueError("Invalid skipped snapshot entry")
    for entry in manifest["notes"]:
        require_sha256(entry["export_sha256"])
        if entry["distribution"] == "full" and entry["sha256"] != entry["export_sha256"]:
            raise ValueError("Full snapshot note differs from deployed digest")
        records[entry["language"]][entry["path"]] = entry
    for lang, expected in records.items():
        mirror = root / f"notes_{lang}"
        require_directory(mirror)
        actual = set()
        for conference_dir in mirror.iterdir():
            require_directory(conference_dir)
            if not any(conference_dir.iterdir()):
                raise ValueError("Unexpected empty snapshot conference directory")
            for area in conference_dir.iterdir():
                require_directory(area)
                if not any(area.iterdir()):
                    raise ValueError("Unexpected empty snapshot area directory")
                for note in area.iterdir():
                    require_regular(note)
                    actual.add(note.relative_to(mirror).as_posix())
        if actual != expected.keys():
            raise ValueError(f"Release snapshot does not match the {lang} manifest file set")
    return records


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("--deployed-zh", "--deployed-en", "--review", "--output"):
        parser.add_argument(arg, required=True, type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(REPO_ROOT / "src"))
    manifest = export_release_notes(args.deployed_zh, args.deployed_en, args.review, args.output)
    print(f"Exported {len(manifest['notes'])} reviewed notes; skipped {len(manifest['skipped'])}")
    for entry in manifest["skipped"]:
        print(f"Skipped {entry['language']}/{entry['path']}: {entry['reason']}")


if __name__ == "__main__":
    main()
