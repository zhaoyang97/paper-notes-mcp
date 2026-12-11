"""Curated cross-conference topic reading lists (Top-100 per topic)."""

from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

if sys.version_info >= (3, 12):
    from typing import TypedDict
else:  # pragma: no cover
    from typing_extensions import TypedDict  # type: ignore[no-redef]

from .facets import distinction_matches, distinction_rank, split_venue, venue_matches, year_matches
from .source_url import WEB_BASE_ZH, build_topic_url

_FRONTMATTER_RE = re.compile(r"^---\r?\n(.*?)\r?\n---\r?\n?", re.DOTALL)
_H1_RE = re.compile(r"<h1>(.*?)</h1>", re.DOTALL)
_HERO_DESC_RE = re.compile(r"<header class=\"pn-topics-hero\">.*?</h1>\s*<p>(.*?)</p>", re.DOTALL)
_CARD_RE = re.compile(
    r"<li class=\"pn-paper-card\"[^>]*data-distinction=\"([^\"]*)\"[^>]*>(.*?)</li>",
    re.DOTALL,
)
_RANK_RE = re.compile(r"<span class=\"pn-paper-rank[^\"]*\">#?(\d+)</span>")
_VENUE_RE = re.compile(r"<span class=\"pn-paper-venue\">(.*?)</span>", re.DOTALL)
_BADGE_RE = re.compile(r"<span class=\"pn-badge[^\"]*\">(.*?)</span>", re.DOTALL)
_TITLE_RE = re.compile(
    r"<h2 class=\"pn-paper-title\"><a href=\"([^\"]+)\">(.*?)</a></h2>",
    re.DOTALL,
)
_SUMMARY_RE = re.compile(r"<p class=\"pn-paper-summary\">(.*?)</p>", re.DOTALL)
_CITE_RE = re.compile(r"(\d+)")
_TAG_RE = re.compile(r"<[^>]+>")


class TopicPaperSchema(TypedDict):
    rank: int
    id: str
    title: str
    venue: str
    venue_series: str
    year: int | None
    distinction: str
    badges: list[str]
    citations: int | None
    summary: str
    source_url: str


class TopicEntrySchema(TypedDict):
    key: str
    label: str
    parent: str
    title: str
    description: str
    total_notes: int
    curated_count: int
    source_url: str
    papers: list[TopicPaperSchema]


class TopicOverviewSchema(TypedDict):
    key: str
    label: str
    parent: str
    total_notes: int
    curated_count: int
    source_url: str


def _strip_tags(raw: str) -> str:
    return html.unescape(_TAG_RE.sub("", raw)).strip()


def _unquote_yaml_scalar(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        inner = value[1:-1]
        return inner.replace("''", "'") if value[0] == "'" else inner
    return value


def _parse_topics_groups(frontmatter: str) -> list[dict[str, Any]]:
    """Parse the ``topics_groups:`` tree from generated topic frontmatter."""
    lines = frontmatter.splitlines()
    start = next((i + 1 for i, line in enumerate(lines) if line.strip() == "topics_groups:"), None)
    if start is None:
        return []

    groups: list[dict[str, Any]] = []
    current_group: dict[str, Any] | None = None
    current_child: dict[str, Any] | None = None
    in_children = False

    for line in lines[start:]:
        if line and not line[0].isspace() and not line.startswith("-"):
            break
        stripped = line.strip()
        if not stripped:
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent == 0 and stripped.startswith("- "):
            current_group = {"children": []}
            groups.append(current_group)
            current_child = None
            in_children = False
            k, _, v = stripped[2:].partition(":")
            current_group[k.strip()] = _unquote_yaml_scalar(v)
        elif current_group is not None and indent == 2:
            if stripped == "children:":
                in_children = True
                current_child = None
            elif in_children and stripped.startswith("- "):
                current_child = {}
                current_group["children"].append(current_child)
                k, _, v = stripped[2:].partition(":")
                current_child[k.strip()] = _unquote_yaml_scalar(v)
            else:
                in_children = False
                k, _, v = stripped.partition(":")
                val: Any = _unquote_yaml_scalar(v)
                if k.strip() == "count" and val.isdigit():
                    val = int(val)
                current_group[k.strip()] = val
        elif current_group is not None and in_children and indent > 2:
            if stripped.startswith("- "):
                current_child = {}
                current_group["children"].append(current_child)
                k, _, v = stripped[2:].partition(":")
                current_child[k.strip()] = _unquote_yaml_scalar(v)
            elif current_child is not None:
                k, _, v = stripped.partition(":")
                val = _unquote_yaml_scalar(v)
                if k.strip() == "count" and val.isdigit():
                    val = int(val)
                current_child[k.strip()] = val

    return groups


def _extract_frontmatter_field(frontmatter: str, field: str) -> str:
    match = re.search(rf"^{re.escape(field)}:[ \t]*(.*)$", frontmatter, re.MULTILINE)
    return _unquote_yaml_scalar(match[1]) if match else ""


def _note_id_from_url(url: str) -> str:
    parsed = urlsplit(url)
    if f"{parsed.scheme}://{parsed.netloc}" != WEB_BASE_ZH:
        return ""
    rel = unquote(parsed.path).strip("/")
    if rel.count("/") < 2:
        return ""
    return rel if rel.endswith(".md") else f"{rel}.md"


def _parse_cards(body: str) -> list[TopicPaperSchema]:
    papers: list[TopicPaperSchema] = []
    for idx, (distinction, card_html) in enumerate(_CARD_RE.findall(body), start=1):
        title_m = _TITLE_RE.search(card_html)
        if not title_m:
            continue
        source_url = html.unescape(title_m[1]).strip()
        title = _strip_tags(title_m[2])
        rank_m = _RANK_RE.search(card_html)
        rank = int(rank_m[1]) if rank_m else idx
        venue_m = _VENUE_RE.search(card_html)
        venue = _strip_tags(venue_m[1]) if venue_m else ""
        series, year = split_venue(venue)
        summary_m = _SUMMARY_RE.search(card_html)
        summary = _strip_tags(summary_m[1]) if summary_m else ""

        badges: list[str] = []
        citations: int | None = None
        for raw_badge in _BADGE_RE.findall(card_html):
            text = _strip_tags(raw_badge)
            if not text:
                continue
            if "引用" in text or "cite" in text.lower():
                cite_m = _CITE_RE.search(text.replace(",", ""))
                if cite_m:
                    citations = int(cite_m[1])
            else:
                badges.append(text)

        papers.append(
            TopicPaperSchema(
                rank=rank,
                id=_note_id_from_url(source_url),
                title=title,
                venue=venue,
                venue_series=series,
                year=year,
                distinction=(distinction or "regular").strip().lower(),
                badges=badges,
                citations=citations,
                summary=summary,
                source_url=source_url,
            )
        )
    return papers


def export_topics(topics_dir: Path, output: Path) -> int:
    """Compile generated ``topics/*/index.md`` pages into a single JSON file."""
    root_index = topics_dir / "index.md"
    groups: list[dict[str, Any]] = []
    meta_by_key: dict[str, tuple[str, str, int]] = {}

    if root_index.is_file():
        fm_match = _FRONTMATTER_RE.match(root_index.read_text(encoding="utf-8"))
        if fm_match:
            groups = _parse_topics_groups(fm_match[1])
            for g in groups:
                key = str(g.get("key") or "")
                if key:
                    meta_by_key[key] = (str(g.get("label") or key), "", int(g.get("count") or 0))
                for child in g.get("children") or []:
                    ckey = str(child.get("key") or "")
                    if ckey:
                        meta_by_key[ckey] = (
                            str(child.get("label") or ckey),
                            key,
                            int(child.get("count") or 0),
                        )

    topics: dict[str, TopicEntrySchema] = {}
    for page in sorted(topics_dir.glob("*/index.md")):
        key = page.parent.name
        if key.startswith("."):
            continue
        raw = page.read_text(encoding="utf-8")
        fm_match = _FRONTMATTER_RE.match(raw)
        fm = fm_match[1] if fm_match else ""
        body = raw[fm_match.end():] if fm_match else raw
        papers = _parse_cards(body)
        if not papers:
            continue

        h1_m = _H1_RE.search(body)
        desc_m = _HERO_DESC_RE.search(body)
        title = _strip_tags(h1_m[1]) if h1_m else _extract_frontmatter_field(fm, "title")
        description = (
            _strip_tags(desc_m[1]) if desc_m else _extract_frontmatter_field(fm, "description")
        )
        parent = _extract_frontmatter_field(fm, "topics_parent")
        label, group_parent, total_notes = meta_by_key.get(key, (key, parent, len(papers)))
        topics[key] = TopicEntrySchema(
            key=key,
            label=label,
            parent=parent or group_parent,
            title=title or label,
            description=description,
            total_notes=total_notes or len(papers),
            curated_count=len(papers),
            source_url=build_topic_url(key, lang="zh"),
            papers=papers,
        )

    if not topics:
        raise ValueError(f"No topic pages found in {topics_dir}")

    payload = {"version": 1, "groups": groups, "topics": topics}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    return len(topics)


class TopicService:
    """Read-only service over the compiled ``topics.json`` snapshot."""

    def __init__(self, path: Path) -> None:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("topics"), dict):
            raise ValueError(f"Invalid topics catalog: {path}")
        self.groups: list[dict[str, Any]] = data.get("groups") or []
        self.topics: dict[str, TopicEntrySchema] = data["topics"]
        self._by_lookup: dict[str, str] = {}
        for key, entry in self.topics.items():
            self._by_lookup[key.casefold()] = key
            label = str(entry.get("label") or "").strip().casefold()
            if label:
                self._by_lookup.setdefault(label, key)

    def list_topics(self) -> list[TopicOverviewSchema]:
        """Return all available topics ordered by total_notes descending."""
        items = [
            TopicOverviewSchema(
                key=entry["key"],
                label=entry["label"],
                parent=entry["parent"],
                total_notes=entry["total_notes"],
                curated_count=entry["curated_count"],
                source_url=entry["source_url"],
            )
            for entry in self.topics.values()
        ]
        items.sort(key=lambda t: (-t["total_notes"], t["key"]))
        return items

    def get_topic(
        self,
        topic: str,
        *,
        venue: str | None = None,
        distinction: str | None = None,
        year_min: int | None = None,
        year_max: int | None = None,
        top_k: int = 20,
    ) -> TopicEntrySchema | None:
        """Fetch one topic's curated reading list with optional filters."""
        cleaned = topic.strip().casefold()
        venue = venue.strip() if venue and venue.strip() else None
        dist_norm = distinction.strip() if distinction and distinction.strip() else None
        if dist_norm and dist_norm.lower() == "all":
            dist_norm = None
        limit = max(1, min(int(top_k), 100))

        def _matches_paper(paper: TopicPaperSchema) -> bool:
            if venue and not venue_matches(paper["venue"], venue):
                return False
            if dist_norm:
                labels = [paper["distinction"], *paper.get("badges", [])]
                if not distinction_matches(labels, dist_norm):
                    return False
            if (year_min is not None or year_max is not None) and not year_matches(
                paper["year"], year_min=year_min, year_max=year_max
            ):
                return False
            return True

        if cleaned in {"all", "*"}:
            seen: set[str] = set()
            collected: list[TopicPaperSchema] = []
            for entry in self.topics.values():
                for paper in entry["papers"]:
                    if not _matches_paper(paper):
                        continue
                    dedup_key = paper["id"] or paper["source_url"] or paper["title"].casefold()
                    if dedup_key in seen:
                        continue
                    seen.add(dedup_key)
                    collected.append(paper)
            collected.sort(
                key=lambda p: (
                    distinction_rank(p.get("badges") or (p["distinction"],)),
                    -(p["citations"] or 0),
                    -(p["year"] or 0),
                    p["rank"],
                    p["title"].casefold(),
                )
            )
            return TopicEntrySchema(
                key="all",
                label="All Topics",
                parent="",
                title="All Curated Topics",
                description="Cross-topic curated papers merged and deduplicated across all topic reading lists.",
                total_notes=len(collected),
                curated_count=len(collected),
                source_url="https://papernotes.org/topics/",
                papers=collected[:limit],
            )

        key = self._by_lookup.get(cleaned) or self._by_lookup.get(cleaned.replace("-", "_").replace(" ", "_"))
        if key is None:
            return None
        entry = self.topics[key]
        filtered = [paper for paper in entry["papers"] if _matches_paper(paper)][:limit]

        return TopicEntrySchema(
            key=entry["key"],
            label=entry["label"],
            parent=entry["parent"],
            title=entry["title"],
            description=entry["description"],
            total_notes=entry["total_notes"],
            curated_count=entry["curated_count"],
            source_url=entry["source_url"],
            papers=filtered,
        )
