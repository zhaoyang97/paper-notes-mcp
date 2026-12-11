"""笔记解析器：从 Markdown 文件提取结构化元数据。"""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

SKIP_FILES = {"TODO.md", "INDEX.md", "AREA_INDEX.md", "index.md"}
SKIP_DIRS = {"javascripts", "stylesheets", ".git", ".github", "site"}
DONE_MARKERS = ["## 核心贡献", "## 方法", "## 核心问题", "## 方法详解", "## 背景与动机"]
STUB_MARKERS = ["待深读论文后补充", "待补充", "摘要暂缺", "待深读"]
MIN_DONE_LINES = 50


@dataclass
class NoteMetadata:
    """单篇论文笔记的结构化元数据。"""
    rel_path: str
    title: str = ""
    venue: str = ""
    area: str = ""
    arxiv_id: str = ""
    code_url: str = ""
    keywords: list[str] = field(default_factory=list)
    summary: str = ""
    is_stub: bool = False
    is_done: bool = False
    line_count: int = 0
    sections: list[str] = field(default_factory=list)
    content: str = ""

    @property
    def conference(self) -> str:
        return self.rel_path.split('/')[0]

    @property
    def area_from_path(self) -> str:
        parts = self.rel_path.split('/')
        return parts[1] if len(parts) >= 3 else ''


def _content_start_after_frontmatter(lines: list[str]) -> int:
    """返回 YAML frontmatter 之后第一行的下标；无 frontmatter 时返回 0。

    用于修复 `# Title` 在 frontmatter 之后、超出固定窗口的问题。
    """
    if not lines or lines[0].strip() != "---":
        return 0
    # 上限 50 行，防止格式错乱时无限扫描
    for i in range(1, min(len(lines), 50)):
        if lines[i].strip() == "---":
            return i + 1
    return 0  # 没找到闭合 ---，按无 frontmatter 处理


def parse_note(filepath: Path, *, notes_root: Path) -> NoteMetadata:
    """解析单篇笔记文件，提取所有元数据。"""
    meta = NoteMetadata(rel_path=filepath.relative_to(notes_root).as_posix())

    try:
        content = filepath.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return meta

    meta.content = content
    lines = content.split("\n")
    meta.line_count = len(lines)

    # 跳过 YAML frontmatter（SEO 用，可变长度），再扫描标题与元数据块
    content_start = _content_start_after_frontmatter(lines)

    # 提取标题（frontmatter 之后的前 5 行）
    for line in lines[content_start:content_start + 5]:
        if line.startswith("# "):
            meta.title = line[2:].strip()
            break

    # 提取元数据字段（frontmatter 之后的前 20 行）
    header = "\n".join(lines[content_start:content_start + 20])

    # 会议
    m = re.search(r"\*\*会议\*\*:\s*(.+)", header)
    if m:
        meta.venue = m.group(1).strip()

    # arXiv ID
    m = re.search(r"arxiv\.org/abs/(\d+\.\d+)", header)
    if m:
        meta.arxiv_id = m.group(1)

    # 代码链接
    m = re.search(r"\*\*代码\*\*:\s*\[.*?\]\((https?://[^)]+)\)", header)
    if m:
        meta.code_url = m.group(1)

    # 领域
    m = re.search(r"\*\*领域\*\*:\s*(.+)", header)
    if m:
        meta.area = m.group(1).strip()

    # 关键词
    m = re.search(r"\*\*关键词\*\*:\s*(.+)", header)
    if m:
        meta.keywords = [k.strip() for k in m.group(1).split(",") if k.strip()]

    # 一句话总结
    for i, line in enumerate(lines):
        if line.strip() == "## 一句话总结":
            for j in range(i + 1, min(i + 4, len(lines))):
                s = lines[j].strip()
                if s:
                    meta.summary = s
                    if s in set(STUB_MARKERS):
                        meta.is_stub = True
                    break
            break

    # 提取所有章节标题
    meta.sections = [
        line.strip() for line in lines
        if line.startswith("## ")
    ]

    # 判断是否完成
    has_markers = any(m in content for m in DONE_MARKERS)
    has_stubs = any(m in content for m in STUB_MARKERS)
    meta.is_done = meta.line_count > MIN_DONE_LINES and has_markers and not has_stubs

    # 从路径补全
    if not meta.area:
        meta.area = meta.area_from_path

    return meta


def scan_all_notes(
    docs_dir: Path,
    venues: list[str] | None = None,
    include_stubs: bool = False,
) -> list[NoteMetadata]:
    """扫描所有笔记文件，返回元数据列表。

    Args:
        docs_dir: 笔记根目录
        venues: 限定会议列表，None 表示所有
        include_stubs: 是否包含 stub 笔记
    """
    notes = []

    for conf_dir in sorted(docs_dir.iterdir()):
        if not conf_dir.is_dir() or conf_dir.name in SKIP_DIRS:
            continue
        if venues and conf_dir.name not in venues:
            continue

        for root, dirs, files in os.walk(conf_dir):
            # 过滤隐藏目录
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            for f in sorted(files):
                if not f.endswith(".md") or f in SKIP_FILES:
                    continue
                fp = Path(root) / f
                meta = parse_note(fp, notes_root=docs_dir)
                if meta.is_stub and not include_stubs:
                    continue
                notes.append(meta)

    return notes
