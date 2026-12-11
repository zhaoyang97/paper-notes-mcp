"""Validate one pinned corpus directory, without modifying it or caching handles."""

from pathlib import Path

from ..search.index import SearchIndex
from ..search.sqlite_index import SQLiteSearchIndex, validate_legacy_postings
from .note_files import verify_markdown
from .paper_list import PaperListService
from .topic_service import TopicService


def validate_corpus(stage: Path, *, require_bilingual_mirrors: bool = False) -> list[str]:
    """Check runtime-selected note indexes, mirrors, and optional catalogs."""
    summary: list[str] = []
    bilingual = require_bilingual_mirrors or (stage / "notes_en").exists()
    for lang in ("zh", "en"):
        idx_path = next(
            (p for ext in (".sqlite3", ".json.gz", ".json")
             if (p := stage / f"bm25_notes_{lang}{ext}").is_file()),
            None,
        )
        mirror = stage / f"notes_{lang}"
        if idx_path is None:
            if require_bilingual_mirrors or mirror.exists():
                raise ValueError(f"{lang}: Markdown mirror needs a matching index")
            continue
        index = SQLiteSearchIndex() if idx_path.suffix == ".sqlite3" else SearchIndex()
        try:
            index.load(idx_path)
            docs = index.documents
            if not docs or type(index.total_docs) is not int or len(docs) != index.total_docs:
                raise ValueError(f"{lang}: empty index or document count mismatch")
            if isinstance(index, SQLiteSearchIndex):
                index.validate_postings()
            else:
                validate_legacy_postings(index)
            if lang == "en" and not mirror.exists() and not require_bilingual_mirrors:
                summary.append(f"{len(docs):,} {lang} indexed (no markdown mirror)")
            else:
                paths = [doc.filepath for doc in docs.values()]
                count = verify_markdown(mirror, paths)
                if bilingual:
                    actual = {file.relative_to(mirror).as_posix() for file in mirror.rglob("*.md")}
                    if len(set(paths)) != len(paths) or set(paths) != actual:
                        raise ValueError(f"{lang}: Markdown mirror and index file sets differ")
                summary.append(f"{count:,} {lang} notes")
        finally:
            if isinstance(index, SQLiteSearchIndex):
                index.close()
    if not summary:
        raise ValueError(
            "No local note index found. Run `papernotes-mcp --download-data` "
            "or set PAPER_NOTES_MCP_DATA_DIR to your corpus directory."
        )

    catalog = stage / "papers_with_notes.jsonl"
    if catalog.is_file():
        summary.append(f"{len(PaperListService(catalog).papers):,} catalog rows")
    topics = stage / "topics.json"
    if topics.is_file():
        summary.append(f"{len(TopicService(topics).topics):,} curated topics")
    return summary
