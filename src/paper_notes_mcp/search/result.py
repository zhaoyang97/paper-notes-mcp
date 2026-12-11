"""Search result records."""

from dataclasses import dataclass


@dataclass
class SearchResult:
    """A scored document used by the note service."""
    doc_id: int
    score: float
    title: str
    filepath: str
    venue: str
    area: str
    arxiv_id: str
    summary: str
    keywords: list[str]
