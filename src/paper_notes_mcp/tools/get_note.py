"""``get_note`` tool — fetch one note as structured sections."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..registry import get_note_service, markdown_dir, with_corpus_snapshot
from ..schemas import NoteDetailOutput, NoteDetailSchema
from ..services.note_files import local_note_file, read_note_body
from ..services.note_sections import parse_sections
from ..services.note_service import NoteService, normalize_arxiv_id
from ..services.source_url import url_from_filepath
from . import READ_ONLY_ANNOTATIONS

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP


def _load_service(lang: str) -> NoteService | None:
    """Load the NoteService for ``lang``, or ``None`` if its index is absent."""
    try:
        return get_note_service(lang=lang)
    except FileNotFoundError:
        return None


_DESCRIPTION = (
    "Fetch one paper note as structured sections (summary, method, results, "
    "limitations, related work). Accepts either the arxiv id (e.g. "
    "'2503.12345') or the index filepath (e.g. 'CVPR2025/llm_agent/foo.md'). "
    "Returns the paper `title` and a `source_url` (its canonical page on "
    "papernotes.org); when citing, link a short descriptive label to the "
    "`source_url` (e.g. `[详细解读](<source_url>)`, or the equivalent in the "
    "user's language) rather than a bare word like 'note'."
)

#: Semantic alias map so English section names advertised in the tool
#: description match Chinese ``## `` headings in zh notes (and vice versa).
_SECTION_ALIASES: dict[str, tuple[str, ...]] = {
    "summary": ("summary", "一句话总结", "核心总结", "tl;dr", "tldr", "overview"),
    "background": ("background", "motivation", "研究背景", "背景与动机", "动机"),
    "method": ("method", "methodology", "approach", "方法", "方法详解", "核心方法"),
    "results": ("results", "experiments", "evaluation", "实验", "实验结果", "实验关键数据"),
    "experiments": ("experiments", "results", "evaluation", "实验", "实验结果", "实验关键数据"),
    "limitations": ("limitations", "discussion", "局限", "局限性", "不足"),
    "related": ("related", "related work", "相关工作"),
}


def _section_matches(heading: str, wanted: list[str]) -> bool:
    """Return True if a markdown section heading matches any requested key."""
    h_lower = heading.strip().lower()
    for req in wanted:
        r = req.strip().lower()
        if not r:
            continue
        if h_lower == r or r in h_lower:
            return True
        aliases = _SECTION_ALIASES.get(r)
        if aliases and any(alias in h_lower for alias in aliases):
            return True
    return False


@with_corpus_snapshot
def get_note_impl(
    id: str,
    sections: list[str] | None = None,
    lang: str = "zh",
) -> NoteDetailSchema:
    """Pure handler shared by the MCP tool wrapper and the test suite."""
    # ``en`` is a partial mirror that may be absent in a zh-only deployment.
    # Load the requested language, but fall back to zh if its index is missing
    # or the note isn't found there, so the tool degrades gracefully instead of
    # raising at the registry layer.
    service = _load_service(lang)
    hit = service.get_hit(id) if service is not None else None
    actual_lang = lang

    md_path = (local_note_file(markdown_dir(lang).resolve(), hit.filepath)
               if hit is not None else None)
    fallback_lang = {"en": "zh", "zh": "en"}.get(lang)
    if fallback_lang is not None and md_path is None:
        fallback_service = _load_service(fallback_lang)
        if fallback_service is not None:
            # A relative path can differ across editions; an arXiv ID alone
            # does not identify a conference entry.
            paths = [id] if hit is None else [hit.filepath]
            if hit is not None and hit.arxiv_id:
                paths.extend(fallback_service.note_paths(hit.venue, hit.arxiv_id))
            mirror = markdown_dir(fallback_lang).resolve()
            for path in dict.fromkeys(paths):
                candidate = fallback_service.get_hit(path)
                if candidate is None:
                    continue
                if hit is not None and (
                    candidate.venue.casefold() != hit.venue.casefold()
                    or normalize_arxiv_id(candidate.arxiv_id or "")
                    != normalize_arxiv_id(hit.arxiv_id or "")
                ):
                    continue
                fallback_path = local_note_file(mirror, candidate.filepath)
                if fallback_path is not None or hit is None:
                    hit, md_path, actual_lang = candidate, fallback_path, fallback_lang
                    break

    if hit is None:
        return NoteDetailSchema(
            title="",
            arxiv_id=id,
            venue="",
            area="",
            keywords=[],
            distinctions=[],
            summary="",
            sections={},
            source_url="",
            language_requested=lang,
            language_actual="",
        )

    try:
        body = read_note_body(md_path) if md_path is not None else ""
    except (OSError, ValueError) as exc:
        raise ValueError(f"Cannot read local note {hit.filepath}: {exc}") from exc
    section_map = parse_sections(body)
    wanted = [s for s in sections or [] if s.strip()]
    missing_sections: list[str] = []
    if wanted:
        section_map = {k: v for k, v in section_map.items() if v and _section_matches(k, wanted)}
        missing_sections = [req for req in wanted if not any(
            _section_matches(heading, [req]) for heading in section_map
        )]

    result = NoteDetailSchema(
        title=hit.title,
        arxiv_id=hit.arxiv_id,
        venue=hit.venue,
        area=hit.area,
        keywords=list(hit.keywords),
        distinctions=list(hit.distinctions),
        summary=hit.summary,
        sections=section_map,
        source_url=url_from_filepath(hit.filepath, lang=actual_lang),
        language_requested=lang,
        language_actual=actual_lang,
    )
    if missing_sections:
        result["missing_sections"] = missing_sections
        result["notice"] = "Some requested sections are unavailable locally. See source_url for the note."
    return result


def register(mcp: FastMCP) -> None:
    @mcp.tool(description=_DESCRIPTION, annotations=READ_ONLY_ANNOTATIONS)
    def get_note(
        id: str,
        sections: list[str] | None = None,
        lang: str = "zh",
    ) -> NoteDetailOutput:
        """Fetch a structured paper note."""
        return NoteDetailOutput(get_note_impl(id=id, sections=sections, lang=lang))
