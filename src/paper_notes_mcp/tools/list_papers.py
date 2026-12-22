"""Browse the compiled conference catalog."""

from __future__ import annotations

from functools import cache, lru_cache
from typing import TYPE_CHECKING
from urllib.parse import unquote, urlsplit

from ..registry import get_note_service, get_paper_list, markdown_dir, with_corpus_snapshot
from ..services.note_files import local_note_file
from ..services.paper_list import Paper, PaperHit
from ..services.source_url import WEB_BASE_EN, WEB_BASE_ZH
from . import READ_ONLY_ANNOTATIONS

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP


_DESCRIPTION = (
    "Browse conference papers by venue/series, topic, acceptance type and code availability. "
    "`acceptance_type` supports official honors and tracks such as 'Oral', 'Spotlight', "
    "'Highlight', 'Best Paper', 'Best Student Paper', 'Award', 'Findings', or 'Poster'. "
    "has_note matches a local note or a published URL. Use has_local_note or "
    "has_published_note to filter separately. Local note IDs can be passed to get_note. "
    "Requires a paper catalog."
)


@with_corpus_snapshot
def list_papers_impl(
    venue: str | None = None,
    area: str | None = None,
    acceptance_type: str | None = None,
    has_code: bool | None = None,
    has_note: bool | None = None,
    sort: str = "recency",
    top_k: int = 50,
    has_local_note: bool | None = None,
    has_published_note: bool | None = None,
) -> list[PaperHit]:
    @lru_cache(maxsize=2)
    def corpus(lang: str):
        try:
            return get_note_service(lang), markdown_dir(lang).resolve()
        except FileNotFoundError:
            return None

    @cache
    def has_local_file(lang: str, path: str) -> bool:
        data = corpus(lang)
        if data is None:
            return False
        return local_note_file(data[1], path) is not None

    def local_note(paper: Paper, lang: str, link: str) -> str:
        data = corpus(lang)
        if data is None:
            return ""
        service, _mirror = data
        paths = service.note_paths(paper["venue"], paper["arxiv_id"])
        if link:
            try:
                parsed = urlsplit(link)
            except ValueError:
                parsed = None
            base = WEB_BASE_ZH if lang == "zh" else WEB_BASE_EN
            if parsed and f"{parsed.scheme}://{parsed.netloc}" == base:
                path = unquote(parsed.path).strip("/").removesuffix(".md") + ".md"
                if path.split("/", 1)[0].casefold() == paper["venue"].casefold():
                    hit = service.get_hit(path)
                    if hit is not None and (not hit.arxiv_id or not paper["arxiv_id"]
                                              or path in paths):
                        paths = (path, *paths)
        return next((path for path in paths if has_local_file(lang, path)), "")

    def local_notes(paper: Paper) -> tuple[str, str]:
        return local_note(paper, "zh", paper["note_zh_url"]), local_note(paper, "en", paper["note_en_url"])

    return get_paper_list().list_papers(
        venue=venue, area=area, acceptance_type=acceptance_type, has_code=has_code,
        has_note=has_note, has_local_note=has_local_note, has_published_note=has_published_note,
        sort=sort, top_k=top_k, local_notes=local_notes,
    )


def register(mcp: FastMCP) -> None:
    mcp.tool(
        name="list_papers",
        description=_DESCRIPTION,
        annotations=READ_ONLY_ANNOTATIONS,
    )(list_papers_impl)
