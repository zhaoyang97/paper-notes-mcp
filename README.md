# paper-notes-mcp

<!-- mcp-name: io.github.zhaoyang97/paper-notes-mcp -->

**中文** | [English](https://github.com/zhaoyang97/paper-notes-mcp/blob/main/README_en.md)

[![CI](https://github.com/zhaoyang97/paper-notes-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/zhaoyang97/paper-notes-mcp/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/Code%20License-MIT-blue.svg)](https://github.com/zhaoyang97/paper-notes-mcp/blob/main/LICENSE)
[![Data: CC BY-NC-SA 4.0](https://img.shields.io/badge/Data%20License-CC%20BY--NC--SA%204.0-lightgrey.svg)](https://github.com/zhaoyang97/paper-notes-mcp/blob/main/LICENSE-DATA)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/zhaoyang97/paper-notes-mcp/blob/main/CONTRIBUTING.md)
[![GitHub issues](https://img.shields.io/github/issues/zhaoyang97/paper-notes-mcp)](https://github.com/zhaoyang97/paper-notes-mcp/issues)

> 把 AI 顶会精读笔记与论文索引接进你的 Coding / Research Agent——本地运行、零运行时网络请求、每条结果自带可引用链接。

`paper-notes-mcp` 是一个本地 stdio **Model Context Protocol（MCP）server**，将 [Paper Notes](https://papernotes.org/) 的结构化论文笔记语料接入 GitHub Copilot、Claude Code、Codex CLI、Cursor、Claude Desktop、Cline、Continue、Gemini CLI、Windsurf 等 MCP 客户端。

- **在线阅读**：[Paper Notes 主站](https://papernotes.org/) · [English Edition](https://en.papernotes.org/) · [Awesome AI Papers](https://awesome.papernotes.org/)
- **热门会议目录**：[NeurIPS 2026](https://papernotes.org/NeurIPS2026/) · [CVPR 2026](https://papernotes.org/CVPR2026/) · [ICLR 2026](https://papernotes.org/ICLR2026/) · [ICML 2026](https://papernotes.org/ICML2026/) · [ACL 2026](https://papernotes.org/ACL2026/)（[English Edition](https://en.papernotes.org/CVPR2026/)）
- **按领域看 Top 100**：[全部领域](https://papernotes.org/topics/)（[LLM 推理](https://papernotes.org/topics/llm_reasoning/) · [LLM Agent](https://papernotes.org/topics/llm_agent/) · [多模态 VLM](https://papernotes.org/topics/multimodal_vlm/) · [自动驾驶](https://papernotes.org/topics/autonomous_driving/) · [English Topics](https://en.papernotes.org/topics/)）
- **经典论文长文**：[Transformer](https://awesome.papernotes.org/era3_attention/2017_transformer/) · [FlashAttention](https://awesome.papernotes.org/era4_foundation_models/2022_flashattention/) · [DeepSeek-R1](https://awesome.papernotes.org/era5_genai_explosion/2025_deepseek_r1/)

## ✨ 核心特性

- **结构化顶会知识库**：覆盖 CVPR、ICCV、ECCV、NeurIPS、ICML、ICLR、ACL、AAAI 等顶会，官方语料默认保留标题、摘要和背景；方法、实验等章节只有随包收录时才可离线读取。
- **多维精准筛选**：支持按会议/系列（如 `CVPR2025` 或 `CVPR`）、年份区间、研究领域、关键词标签，以及官方荣誉（`Oral` / `Spotlight` / `Highlight` / `Best Paper`）组合过滤。
- **高质量中文与相似检索**：检索层支持 CJK bigram 分词；`find_similar` 采用 `keywords + title + summary` 加权 BM25、关键词 Jaccard、同领域/同会议加权与 MMR 多样化重排，避免返回近重复论文。
- **离线运行 & 可引用来源**：语料下载后完全在本地执行，运行时不发网络请求；每条结果均附带规范化的 `source_url`，便于 agent 在回答中直接引用。

## 🚀 快速开始

> 一键安装需要 PyPI 包和官方语料均已发布。发布前，可按下方[本地开发](#本地开发)用测试数据试跑。

在 Claude Code、Codex CLI、Copilot、Cursor 等任意 agent 里直接输入：

> 请参考 https://github.com/zhaoyang97/paper-notes-mcp/blob/main/docs/install-with-agent.md ，帮我安装 paper-notes-mcp 这个 MCP server。

agent 会自动完成语料下载、完整性校验、客户端配置与冒烟验证。如需手动安装或查看各客户端（Claude Code / Codex / VS Code / Cursor / Claude Desktop 等）配置，请参阅 [docs/manual-install.md](https://github.com/zhaoyang97/paper-notes-mcp/blob/main/docs/manual-install.md)。

### 示例调用流

```text
User: 帮我找 3 篇 CVPR 2025 的 GUI Agent 论文，重点看第一篇的方法，再推荐几篇相关工作。

Agent:
  1. search_notes(query="GUI agent", venue="CVPR2025", top_k=3)
     → 返回排序后的论文列表（含 id、venue、distinctions、keywords、summary、source_url）
  2. get_note(id="CVPR2025/llm_agent/...", sections=["summary", "method"])
     → 返回已有章节；如果 missing_sections 列出 method，通过 source_url 查看网页版
  3. find_similar(id="CVPR2025/llm_agent/...", top_k=5)
     → 基于加权 BM25 + 关键词 Jaccard + 领域加权 + MMR 多样化返回相关论文
```

## 🧰 工具与资源

### MCP Tools

| 工具 | 用途 | 依赖数据 |
|------|------|----------|
| `search_notes` | BM25 关键词检索（支持 CJK bigram 分词，以及 venue/series、area、year、keywords、distinction 多维过滤） | 笔记索引 |
| `get_note` | 按 `sections` 读取单篇结构化笔记（支持 `id` 或 arXiv ID） | 本地笔记 |
| `find_similar` | 改进版相似论文推荐（加权 BM25 + 关键词 Jaccard + 领域/会议加权 + MMR 去重） | 笔记索引 |
| `get_paper_meta` | 按 arXiv ID 查询所属会议、子领域、中英文笔记链接与代码仓库链接 | 笔记 / 论文清单 |
| `list_papers` | 按会议、领域、录用类型（Oral/Spotlight/Best Paper 等）、有无代码与笔记状态浏览论文 | 论文清单（可选） |
| `get_topic_papers` | 浏览跨会议按领域精选 Top-100 阅读榜单（综合荣誉、引用与年份排序） | 专题数据（可选） |

**调用约定**：

- `search_notes` 与 `find_similar` 返回的 `id` 和 `language_actual` 可直接传给 `get_note(id=..., lang=...)`，即使该论文没有 arXiv ID。
- `search_notes` 设定 `distinction`（如 `"oral"`、`"best paper"`）时允许省略 `query`，直接浏览本地索引中带相应标签的论文；官方摘录不保留荣誉标签。
- 论文清单中的 `local_note_zh_id` / `local_note_en_id` 对应本地可读笔记；可用 `has_local_note` 与 `has_published_note` 分别筛选本地正文与在线网页链接（`has_note` 匹配任一）。

### MCP Resources

```text
papernotes://note/{venue}/{area}/{slug}
papernotes://topic/{topic}
papernotes://venue/{venue}
```

读取任意 Resource 时会自动在正文顶部附加 `> Source: <canonical_url>`，确保引用来源可追溯。

<a name="本地开发"></a>

## 🛠️ 本地开发

```bash
git clone https://github.com/zhaoyang97/paper-notes-mcp
cd paper-notes-mcp
pip install -e ".[dev]"

# 用测试数据验证 stdio 搜索和读笔记
python -m pytest -q tests/test_stdio_smoke.py

# 从本地 Paper-Notes/docs 目录构建测试语料
python scripts/build_index.py --lang zh --zh-docs /path/to/Paper-Notes/docs --venues CVPR2025 --out .local-corpus

# 启动 stdio MCP server
PAPER_NOTES_MCP_DATA_DIR="$PWD/.local-corpus" python -m paper_notes_mcp

# 运行测试
pytest -q
```

## 📜 协议

代码与官方语料分别授权：

- **代码**（`src/paper_notes_mcp/` 除 `data/` 外、`scripts/`、`tests/`）：**MIT**，见 [LICENSE](https://github.com/zhaoyang97/paper-notes-mcp/blob/main/LICENSE)。允许商业使用。
- **官方 Paper Notes 语料**（通过 GitHub Releases 单独分发）：**CC BY-NC-SA 4.0**（署名－非商业性使用－相同方式共享），见 [LICENSE-DATA](https://github.com/zhaoyang97/paper-notes-mcp/blob/main/LICENSE-DATA)。用户自带数据仍按其来源授权；本地建索引不会改变授权。

## 🔗 相关项目

- [Paper Notes 主站](https://papernotes.org/) / [English Edition](https://en.papernotes.org/) —— 在线阅读全部 AI 顶会论文笔记与 Top 100 专题
- [Awesome-Papers](https://github.com/zhaoyang97/Awesome-Papers)（[在线阅读](https://awesome.papernotes.org/)）—— 经典 AI 论文双语深度解读
- [Paper-Notes](https://github.com/zhaoyang97/Paper-Notes) —— 上游论文笔记公开仓库
- [papers-with-notes](https://github.com/zhaoyang97/papers-with-notes) —— 按会议整理的论文索引清单（arXiv + Code + 笔记）

## 🤝 参与贡献

欢迎提交 Issue 和 Pull Request：

- 遇到 Bug、检索效果问题或希望支持新工具 / 客户端，请在 [Issues](https://github.com/zhaoyang97/paper-notes-mcp/issues) 反馈。
- 欢迎直接提 PR 改进检索排序、功能、测试或文档，本地开发与提交规范见 [CONTRIBUTING.md](https://github.com/zhaoyang97/paper-notes-mcp/blob/main/CONTRIBUTING.md)。
