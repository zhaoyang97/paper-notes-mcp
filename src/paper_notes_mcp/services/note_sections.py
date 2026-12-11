"""Fence-aware scanning of paper-note Markdown sections."""

from __future__ import annotations

import re

_SECTION_RE = re.compile(r"^ {0,3}##[ \t]+(.+?)[ \t]*$")
_FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


def scan_sections(body: str) -> list[tuple[str, str]]:
    """Return top-level H2 sections in order, preserving repeated headings."""
    out: list[tuple[str, str]] = []
    fence = ""
    title = ""
    content: list[str] = []

    def save() -> None:
        if title:
            out.append((title, "\n".join(content).strip()))

    for line in body.splitlines():
        marker = _FENCE_RE.match(line)
        if marker:
            delim, tail = marker.groups()
            if fence:
                if delim[0] == fence[0] and len(delim) >= len(fence) and not tail.strip():
                    fence = ""
            elif delim[0] != "`" or "`" not in tail:
                fence = delim
            content.append(line)
            continue
        heading = _SECTION_RE.match(line) if not fence else None
        if heading:
            save()
            title = re.sub(r"[ \t]+#+$", "", heading[1]).strip()
            content.clear()
        else:
            content.append(line)
    save()
    return out


def parse_sections(body: str) -> dict[str, str]:
    """Return the legacy section map, joining repeated headings with blank lines."""
    out: dict[str, str] = {}
    for title, value in scan_sections(body):
        if title in out:
            value = (out[title] + "\n\n" + value).strip()
        out[title] = value
    return out
