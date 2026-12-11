"""Vendored & trimmed copy of ``paper_notes/src/config.py``.

This file is **intentionally divergent** from upstream — see ``../README.md``.
The diffs vs. upstream are:

1. ``DOCS_DIR`` is overridable via the ``PAPER_NOTES_DOCS_DIR`` env var, and
   falls back to the wheel-bundled ``data/notes_zh/`` directory (upstream
   defaults to ``paper_notes/docs``).
2. ``CATEGORY_KEYWORDS`` and ``get_*`` helpers from upstream are dropped —
   they support the reclassify-paper workflow which is out of scope for this
   MCP server.

The sync skill is told to **skip** auto-syncing this file; touch it by hand
only when upstream changes ``SKIP_FILES`` / ``DONE_MARKERS`` / ``AREA_NAMES``
in a way we need to mirror.
"""

import os
from pathlib import Path

# ─── 路径 ───
ROOT = Path(__file__).resolve().parent.parent
_DEFAULT_DOCS = ROOT / "data" / "notes_zh"
DOCS_DIR = Path(os.environ.get("PAPER_NOTES_DOCS_DIR", str(_DEFAULT_DOCS)))
MKDOCS_YML = ROOT / "mkdocs.yml"  # placeholder, unused at runtime

# ─── 笔记判定 ───
SKIP_FILES = {"TODO.md", "INDEX.md", "AREA_INDEX.md", "index.md"}
SKIP_DIRS = {"javascripts", "stylesheets", ".git", ".github", "site"}

DONE_MARKERS = ["## 核心贡献", "## 方法", "## 核心问题", "## 方法详解", "## 背景与动机"]
STUB_MARKERS = ["待深读论文后补充", "待补充", "摘要暂缺", "待深读"]
META_FILES = ("TODO.md", "INDEX.md", "AREA_INDEX.md", "index.md")

MIN_DONE_LINES = 50

# ─── 会议 ───
CONF_ORDER = [
    "ICLR2026", "NeurIPS2025", "ACL2025",
    "AAAI2026", "CVPR2026", "ICCV2025",
    "CVPR2025", "ECCV2024", "arxiv2026",
]

CONF_EMOJI = {
    "CVPR": "📷", "ICCV": "📹", "ECCV": "🎞️",
    "NeurIPS": "🧠", "AAAI": "🤖", "ACL": "💬",
    "ICLR": "🔬", "arxiv": "📄",
}

# ─── 领域 ───
AREA_NAMES = {
    "3d_vision": ("3D 视觉", "🧊"),
    "3d_reconstruction": ("重建与渲染", "🧱"),
    "3d_generation": ("3D生成与编辑", "🪄"),
    "3d_understanding": ("3D表示与场景理解", "🗺️"),
    "depth_stereo": ("深度、法线与立体", "📏"),
    "localization_slam": ("几何匹配与定位", "🧭"),
    "ai_safety": ("AI 安全", "🛡️"),
    "anomaly_detection": ("异常检测", "🔍"),
    "audio_speech": ("音频/语音", "🎵"),
    "autonomous_driving": ("自动驾驶", "🚗"),
    "federated_learning": ("联邦学习", "🤝"),
    "hallucination": ("幻觉检测", "👻"),
    "human_understanding": ("人体理解", "🧑"),
    "image_generation": ("图像生成", "🎨"),
    "image_restoration": ("图像恢复", "🖼️"),
    "llm_agent": ("LLM Agent", "🦾"),
    "llm_alignment": ("对齐 / RLHF", "⚖️"),
    "llm_efficiency": ("LLM 效率", "⚡"),
    "llm_nlp": ("LLM 其他", "💬"),
    "llm_reasoning": ("LLM 推理", "💡"),
    "medical_imaging": ("医学图像", "🏥"),
    "model_compression": ("模型压缩", "📦"),
    "multimodal_vlm": ("多模态 VLM", "👁️"),
    "nlp_generation": ("文本生成", "✍️"),
    "nlp_understanding": ("NLP 理解", "📖"),
    "object_detection": ("目标检测", "🎯"),
    "optimization": ("优化/理论", "📐"),
    "others": ("其他", "📂"),
    "reinforcement_learning": ("强化学习", "🎮"),
    "remote_sensing": ("遥感", "🛰️"),
    "robotics": ("机器人/具身智能", "🤖"),
    "segmentation": ("语义分割", "✂️"),
    "self_supervised": ("自监督/表示学习", "🔄"),
    "time_series": ("时间序列", "📈"),
    "video_understanding": ("视频理解", "🎬"),
}


def get_conf_emoji(conf_name: str) -> str:
    """返回会议对应的 emoji。"""
    for prefix, emoji in CONF_EMOJI.items():
        if conf_name.startswith(prefix):
            return emoji
    return "📄"


def get_area_display(area_key: str) -> tuple[str, str]:
    """返回 (中文名, emoji)。"""
    return AREA_NAMES.get(area_key, (area_key, "📄"))


def data_dir() -> Path:
    """Path to the wheel-bundled data directory (``src/paper_notes_mcp/data``)."""
    return ROOT / "data"
