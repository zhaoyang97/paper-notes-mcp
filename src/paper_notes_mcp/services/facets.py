"""Facet helpers: derive structured filters (venue series, year, keywords)
from the flat ``venue`` string the BM25 index stores.

The upstream index models a paper's venue as a single fused string such as
``"CVPR2025"`` — conference series and year are not separate fields. Rather
than re-index (the vendored ``IndexDocument`` schema is frozen by the
exact-copy contract), we derive ``(series, year)`` at query time here and
post-filter the BM25 candidate pool in :class:`~.note_service.NoteService`.

All matching is case-insensitive and punctuation-insensitive so an agent can
pass ``venue="cvpr"``, ``"CVPR 2025"`` or ``"CVPR2025"`` interchangeably.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

#: ``<letters><4-digit-year>`` — matches CVPR2025 / NeurIPS2025 / arxiv2026 / …
_VENUE_RE = re.compile(r"^([A-Za-z]+)(\d{4})$")

#: Strip everything but ascii letters/digits for tolerant equality.
_NON_ALNUM = re.compile(r"[^a-z0-9]+")
_FRONTMATTER_RE = re.compile(r"^---\r?\n(.*?)\r?\n---\r?\n?", re.DOTALL)
_AWARD_MARKERS = (
    "best",
    "award",
    "outstanding",
    "honorable mention",
    "honourable mention",
    "runner-up",
    "runner up",
)
_DISTINCTION_PRIORITY = (
    "best paper",
    "best student paper",
    "best paper runner-up",
    "outstanding paper",
    "best social impact paper",
    "best resource paper",
    "best theme paper",
    "best paper honorable mention",
    "best student paper honorable mention",
    "outstanding paper honorable mention",
    "honorable mention",
    "best poster",
    "oral",
    "spotlight",
    "highlight",
    "sac highlight",
)


def extract_distinctions(markdown: str) -> list[str]:
    """Extract official paper distinctions from YAML frontmatter.

    Supports both block-list and inline-list YAML under ``distinctions`` or
    ``paper_distinctions`` without requiring PyYAML.
    """
    fm_match = _FRONTMATTER_RE.match(markdown)
    if not fm_match:
        return []
    lines = fm_match[1].splitlines()
    found: list[str] = []
    in_list = False
    for line in lines:
        if in_list:
            stripped = line.strip()
            if stripped.startswith("- "):
                val = stripped[2:].strip().strip("'\"")
                if val and val not in found:
                    found.append(val)
                continue
            if stripped and not line[0].isspace():
                in_list = False
            elif not stripped:
                continue
            else:
                in_list = False
        key, sep, rest = line.partition(":")
        if not sep or key.strip() not in {"distinctions", "paper_distinctions"}:
            continue
        val = rest.strip()
        if not val:
            in_list = True
            continue
        if val.startswith("[") and val.endswith("]"):
            for item in val[1:-1].split(","):
                cleaned = item.strip().strip("'\"")
                if cleaned and cleaned not in found:
                    found.append(cleaned)
        else:
            cleaned = val.strip("'\"")
            if cleaned and cleaned not in found:
                found.append(cleaned)
    return found


def distinction_rank(distinctions: Iterable[str]) -> int:
    """Return a sortable rank for a paper's highest distinction (lower is higher honor)."""
    best = len(_DISTINCTION_PRIORITY) + 1
    for raw in distinctions:
        low = raw.strip().lower()
        if not low:
            continue
        for idx, marker in enumerate(_DISTINCTION_PRIORITY):
            if low == marker or marker in low:
                if idx < best:
                    best = idx
                break
        else:
            if any(m in low for m in _AWARD_MARKERS):
                best = min(best, len(_DISTINCTION_PRIORITY) - 4)
    return best


def distinction_matches(
    doc_distinctions: Iterable[str],
    query_distinction: str | None,
) -> bool:
    """Return True if ``doc_distinctions`` satisfies a distinction / honor filter.

    Supports broad buckets (``award``, ``best paper``, ``oral``, ``spotlight``,
    ``highlight``) as well as exact / substring labels (``Best Student Paper``,
    ``SAC Highlight``, ``Honorable Mention``, ``Poster``, ``Findings``, etc.).
    """
    if not query_distinction:
        return True
    q = query_distinction.strip().lower().replace("_", " ").replace("-", " ")
    q = re.sub(r"\s+", " ", q)
    if not q or q == "all":
        return True
    labels = [
        re.sub(r"\s+", " ", d.strip().lower().replace("_", " ").replace("-", " "))
        for d in doc_distinctions
        if d and d.strip()
    ]
    if not labels:
        return False
    if q in {"award", "awards", "best", "prize", "honors", "honor"}:
        return any(any(m in label for m in _AWARD_MARKERS) for label in labels)
    if q == "best paper":
        return any(
            ("best" in label and "paper" in label)
            or "outstanding paper" in label
            or "honorable mention" in label
            or "honourable mention" in label
            for label in labels
        )
    if q in {"spotlight", "highlight"}:
        # Direct match first, and allow spotlight/highlight to match SAC Highlight too.
        return any(q in label for label in labels)
    return any(q == label or q in label for label in labels)


def split_venue(venue: str) -> tuple[str, int | None]:
    """Split a fused venue string into ``(series, year)``.

    ``"CVPR2025"`` -> ``("CVPR", 2025)``; ``"arxiv2026"`` -> ``("arxiv", 2026)``.
    If the string has no trailing 4-digit year, returns ``(venue, None)``.
    """
    if not venue:
        return "", None
    m = _VENUE_RE.match(venue.strip())
    if not m:
        return venue.strip(), None
    return m.group(1), int(m.group(2))


def venue_year(venue: str) -> int | None:
    """Convenience: just the year component of a fused venue string."""
    return split_venue(venue)[1]


def venue_series(venue: str) -> str:
    """Convenience: just the conference-series component (e.g. ``"CVPR"``)."""
    return split_venue(venue)[0]


def _normalize(s: str) -> str:
    return _NON_ALNUM.sub("", s.lower())


def venue_matches(doc_venue: str, query_venue: str | None) -> bool:
    """Return True if ``doc_venue`` satisfies a (possibly partial) venue filter.

    The filter may be:

    * a full fused venue — ``"CVPR2025"`` / ``"cvpr 2025"`` (exact, normalized)
    * a conference series only — ``"CVPR"`` (matches every CVPR year)
    """
    if not query_venue:
        return True
    q = _normalize(query_venue)
    if not q:
        return True
    if _normalize(doc_venue) == q:
        return True
    # Series-only filter (e.g. "cvpr") matches any year of that series.
    return _normalize(venue_series(doc_venue)) == q


def year_matches(
    doc_year: int | None,
    *,
    year: int | None = None,
    year_min: int | None = None,
    year_max: int | None = None,
) -> bool:
    """Return True if ``doc_year`` falls within the requested year constraints.

    Docs whose year could not be parsed are excluded as soon as any year
    constraint is supplied (they cannot be proven to match).
    """
    if year is None and year_min is None and year_max is None:
        return True
    if doc_year is None:
        return False
    if year is not None and doc_year != year:
        return False
    if year_min is not None and doc_year < year_min:
        return False
    if year_max is not None and doc_year > year_max:
        return False
    return True


def keywords_match(
    doc_keywords: Iterable[str],
    *,
    keywords_any: Iterable[str] | None = None,
    keywords_all: Iterable[str] | None = None,
) -> bool:
    """Return True if the doc's keyword tags satisfy the keyword facets.

    A filter term *matches* a doc when it is a case-insensitive substring of
    any of the doc's keyword tags (so ``"diffusion"`` matches the tag
    ``"diffusion model"``). ``keywords_all`` requires every term to match;
    ``keywords_any`` requires at least one.
    """
    if not keywords_any and not keywords_all:
        return True
    tags = [k.lower() for k in doc_keywords if k]

    def _hit(term: str) -> bool:
        t = term.lower().strip()
        return bool(t) and any(t in tag for tag in tags)

    if keywords_all and not all(_hit(t) for t in keywords_all if t and t.strip()):
        return False
    if keywords_any and not any(_hit(t) for t in keywords_any if t and t.strip()):
        return False
    return True
