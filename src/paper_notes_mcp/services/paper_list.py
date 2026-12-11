"""Compact conference catalog, independent of the note search index."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path

if sys.version_info >= (3, 12):
    from typing import TypedDict
else:  # pragma: no cover
    from typing_extensions import TypedDict  # type: ignore[no-redef]

from .facets import distinction_matches, distinction_rank, venue_matches
from .note_service import normalize_arxiv_id


class Paper(TypedDict):
    id: str
    title: str
    venue: str
    venue_series: str
    year: int
    arxiv_id: str
    topics: list[str]
    acceptance_types: list[str]
    code_url: str
    note_zh_url: str
    note_en_url: str


class PaperHit(Paper):
    local_note_zh_id: str
    local_note_en_id: str



def _merge_distinctions(existing: list[str], extra: list[str]) -> list[str]:
    merged: list[str] = []
    seen: set[str] = set()
    for label in (*extra, *existing):
        cleaned = str(label).strip()
        if not cleaned:
            continue
        key = cleaned.casefold()
        if key not in seen:
            seen.add(key)
            merged.append(cleaned)
    merged.sort(key=lambda lbl: distinction_rank((lbl,)))
    return merged


def export_catalog(
    source: Path,
    output: Path,
    *,
    distinctions_by_arxiv: dict[tuple[str, str], list[str]] | None = None,
    distinctions_by_filepath: dict[str, list[str]] | None = None,
) -> None:
    from urllib.parse import unquote, urlsplit

    files = sorted(source.glob("*.jsonl"))
    if not files:
        raise ValueError(f"No conference JSONL files found in {source}")
    with output.open("w", encoding="utf-8") as dest:
        for path in files:
            with path.open(encoding="utf-8") as stream:
                for line in stream:
                    if not line.strip():
                        continue
                    row = json.loads(line)
                    types = row.get("paper_type") or []
                    series, year = row["venue"], int(row["year"])
                    venue = f"{series}{year}"
                    arxiv_id = normalize_arxiv_id(row.get("arxiv_id") or "")
                    note_zh_url = row.get("notes_url") or ""
                    base_types = [types] if isinstance(types, str) else list(types)
                    extra_types: list[str] = []
                    if distinctions_by_arxiv and arxiv_id:
                        extra_types.extend(
                            distinctions_by_arxiv.get((venue.casefold(), arxiv_id), ())
                        )
                    if distinctions_by_filepath and note_zh_url:
                        rel = unquote(urlsplit(note_zh_url).path).strip("/").removesuffix(".md") + ".md"
                        extra_types.extend(distinctions_by_filepath.get(rel, ()))
                    acceptance_types = _merge_distinctions(base_types, extra_types)
                    paper = Paper(
                        id=row["id"], title=row["title"], venue=venue,
                        venue_series=series, year=year,
                        arxiv_id=arxiv_id,
                        topics=row.get("topics") or [],
                        acceptance_types=acceptance_types,
                        code_url=row.get("code_url") or "", note_zh_url=note_zh_url,
                        note_en_url=row.get("notes_url_en") or "",
                    )
                    dest.write(json.dumps(paper, ensure_ascii=False, separators=(",", ":")) + "\n")


class PaperListService:
    def __init__(self, path: Path):
        with path.open(encoding="utf-8") as stream:
            self.papers: list[Paper] = [json.loads(line) for line in stream if line.strip()]
        self.papers.sort(key=lambda p: (-p["year"], p["title"].casefold(), p["id"]))
        self.by_arxiv: dict[str, Paper] = {}
        self.by_venue_arxiv: dict[tuple[str, str], Paper] = {}
        for paper in self.papers:
            arxiv_id = paper["arxiv_id"]
            if arxiv_id:
                self.by_arxiv.setdefault(arxiv_id, paper)
                key = (paper["venue"].casefold(), arxiv_id)
                current = self.by_venue_arxiv.get(key)
                if current is None or (not current["code_url"] and paper["code_url"]):
                    self.by_venue_arxiv[key] = paper

    def list_papers(
        self, *, venue: str | None = None, area: str | None = None,
        acceptance_type: str | None = None, has_code: bool | None = None,
        has_note: bool | None = None, has_local_note: bool | None = None,
        has_published_note: bool | None = None, sort: str = "recency", top_k: int = 50,
        local_notes: Callable[[Paper], tuple[str, str]],
    ) -> list[PaperHit]:
        if sort not in {"recency", "title"}:
            raise ValueError("sort must be 'recency' or 'title'")
        area = area.strip().casefold() if area else ""
        acceptance_type = acceptance_type.strip() if acceptance_type and acceptance_type.strip() else ""
        candidates = self.papers if sort == "recency" else sorted(
            self.papers, key=lambda p: p["title"].casefold(),
        )
        limit = max(1, min(top_k, 200))
        results: list[PaperHit] = []
        for p in candidates:
            if not (venue_matches(p["venue"], venue)
                    and (not area or any(area == t.casefold() for t in p["topics"]))
                    and (not acceptance_type or distinction_matches(p["acceptance_types"], acceptance_type))
                    and (has_code is None or bool(p["code_url"]) == has_code)):
                continue
            published = bool(p["note_zh_url"] or p["note_en_url"])
            if has_published_note is not None and published != has_published_note:
                continue
            if published and has_note is False:
                continue
            zh_id, en_id = local_notes(p)
            local = bool(zh_id or en_id)
            if has_local_note is not None and local != has_local_note:
                continue
            if has_note is not None and (local or published) != has_note:
                continue
            results.append(PaperHit(**p, local_note_zh_id=zh_id, local_note_en_id=en_id))
            if len(results) >= limit:
                break
        return results

    def get_meta(self, arxiv_id: str, *, venue: str | None = None) -> Paper | None:
        if venue is not None:
            return self.by_venue_arxiv.get((venue.casefold(), arxiv_id))
        paper = self.by_arxiv.get(arxiv_id)
        return self.get_meta(arxiv_id, venue=paper["venue"]) if paper else None
