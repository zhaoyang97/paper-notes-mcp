"""Tokenize English words and Chinese characters for lexical retrieval."""

import re


def tokenize_unigrams(text: str) -> list[str]:
    """简单分词：小写化 + 按非字母数字拆分。

    对中英文混合文本进行基础的 unigram 分词。
    英文按空格和标点切分；中文按单字切分。
    """
    text = text.lower()
    # 去 LaTeX
    text = re.sub(r"\$[^$]*\$", " ", text)
    text = re.sub(r"\\[a-zA-Z]+\{[^}]*\}", " ", text)
    # 拆分中文字符
    text = re.sub(r"([\u4e00-\u9fff])", r" \1 ", text)
    # 按非字母数字下划线拆分
    tokens = re.findall(r"[a-z0-9\u4e00-\u9fff_]+", text)
    # 过滤太短的 token
    return [t for t in tokens if len(t) > 1 or "\u4e00" <= t <= "\u9fff"]


def _is_single_cjk(token: str) -> bool:
    return len(token) == 1 and "\u4e00" <= token <= "\u9fff"


def cjk_bigrams(unigrams: list[str]) -> list[str]:
    """Return adjacent-CJK-character bigrams from a unigram token list.

    The unigram tokenizer already isolates each CJK character as its own
    token, so two consecutive single-CJK tokens correspond to two adjacent
    characters in the source text. English tokens break adjacency (correctly).
    """
    out: list[str] = []
    for i in range(len(unigrams) - 1):
        a, b = unigrams[i], unigrams[i + 1]
        if _is_single_cjk(a) and _is_single_cjk(b):
            out.append(a + b)
    return out


def tokenize_cjk(text: str) -> list[str]:
    """Return unigram tokens followed by CJK bigrams."""
    base = tokenize_unigrams(text)
    return base + cjk_bigrams(base)


#: Lightweight bilingual query-expansion table for common AI concepts whose
#: Chinese phrasing rarely appears verbatim in English-keyworded notes.
_BILINGUAL_SYNONYMS: tuple[tuple[str, str], ...] = (
    ("即插即用", "plug and play"),
    ("零样本", "zero shot"),
    ("少样本", "few shot"),
    ("思维链", "chain of thought"),
    ("强化学习", "reinforcement learning"),
    ("对比学习", "contrastive learning"),
    ("自监督", "self supervised"),
    ("知识蒸馏", "knowledge distillation"),
    ("模型压缩", "model compression"),
    ("量化", "quantization"),
    ("剪枝", "pruning"),
    ("扩散模型", "diffusion model"),
    ("多模态", "multimodal"),
    ("检索增强", "retrieval augmented"),
    ("具身智能", "embodied"),
    ("世界模型", "world model"),
    ("自动驾驶", "autonomous driving"),
    ("目标检测", "object detection"),
    ("语义分割", "semantic segmentation"),
    ("图像恢复", "image restoration"),
    ("长上下文", "long context"),
    ("幻觉", "hallucination"),
    ("微调", "fine tuning"),
    ("对齐", "alignment"),
    ("越狱", "jailbreak"),
    ("推理加速", "inference acceleration"),
    ("稀疏注意力", "sparse attention"),
    ("测试时", "test time"),
)


def expand_bilingual_query(query: str) -> str:
    """Append bilingual counterpart terms when a known AI concept appears.

    Only adds the counterpart that is not already present in ``query`` so
    mixed-language queries don't get double-weighted.
    """
    if not query:
        return query
    q_lower = query.lower()
    extras: list[str] = []
    for zh, en in _BILINGUAL_SYNONYMS:
        has_zh = zh in query
        has_en = en in q_lower or en.replace(" ", "-") in q_lower
        if has_zh and not has_en:
            extras.append(en)
        elif has_en and not has_zh:
            extras.append(zh)
    if not extras:
        return query
    return query + " " + " ".join(extras)
