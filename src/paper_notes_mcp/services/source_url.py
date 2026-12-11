"""Canonical web URL builder for paper-notes resources.

This is the single source of truth for translating ``(venue, area, slug)``
tuples to the public papernotes.org / en.papernotes.org URLs that are
returned in every MCP tool result and prepended to every resource read.

Keeping it isolated means the SEO citation strategy can be
audited from one file.
"""

from __future__ import annotations

WEB_BASE_ZH = "https://papernotes.org"
WEB_BASE_EN = "https://en.papernotes.org"


def build_note_url(venue: str, area: str, slug: str, *, lang: str = "zh") -> str:
    """Return the canonical web URL for a single paper note.

    The slug should NOT include the trailing ``.md`` — strip it first.
    """
    base = WEB_BASE_EN if lang == "en" else WEB_BASE_ZH
    return f"{base}/{venue}/{area}/{slug}/"


def url_from_filepath(filepath: str, *, lang: str = "zh") -> str:
    """Translate an index ``filepath`` (e.g. ``CVPR2025/llm_agent/foo.md``)
    to a canonical web URL.

    Handles both ``.md`` and slash-only inputs.
    """
    rel = filepath.replace("\\", "/")
    if rel.endswith(".md"):
        rel = rel[:-3]
    parts = rel.split("/")
    if len(parts) < 3:
        # Fallback: just attach as-is under the base
        base = WEB_BASE_EN if lang == "en" else WEB_BASE_ZH
        return f"{base}/{rel}/"
    venue, area, slug = parts[0], parts[1], "/".join(parts[2:])
    return build_note_url(venue, area, slug, lang=lang)


def build_venue_url(venue: str, *, lang: str = "zh") -> str:
    base = WEB_BASE_EN if lang == "en" else WEB_BASE_ZH
    return f"{base}/{venue}/"


def build_area_url(venue: str, area: str, *, lang: str = "zh") -> str:
    base = WEB_BASE_EN if lang == "en" else WEB_BASE_ZH
    return f"{base}/{venue}/{area}/"


def build_topic_url(topic: str, *, lang: str = "zh") -> str:
    base = WEB_BASE_EN if lang == "en" else WEB_BASE_ZH
    return f"{base}/topics/{topic}/"
