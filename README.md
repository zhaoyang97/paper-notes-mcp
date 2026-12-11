# paper-notes-mcp

<!-- mcp-name: io.github.zhaoyang97/paper-notes-mcp -->

**中文** | [English](README_en.md)

[![CI](https://github.com/zhaoyang97/paper-notes-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/zhaoyang97/paper-notes-mcp/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/Code%20License-MIT-blue.svg)](LICENSE)
[![Data: CC BY-NC-SA 4.0](https://img.shields.io/badge/Data%20License-CC%20BY--NC--SA%204.0-lightgrey.svg)](LICENSE-DATA)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)
[![GitHub issues](https://img.shields.io/github/issues/zhaoyang97/paper-notes-mcp)](https://github.com/zhaoyang97/paper-notes-mcp/issues)

在 agent 里检索 AI 顶会笔记、阅读正文并查找相关论文。

`paper-notes-mcp` 是一个本地 Model Context Protocol（MCP）server，把 [Paper-Notes](https://papernotes.org) 的论文笔记、跨会议精选榜单和会议论文索引接进 GitHub Copilot、Claude Code、Cursor、Codex CLI、Cline、Continue、Gemini CLI、Windsurf 等 MCP host。你的 agent 不再只会临时搜 arXiv，而是可以直接检索一个已经被人和 LLM 精读、归类、结构化整理过的 AI 论文知识库。

- 在线按领域阅读 Top 100：[全部领域](https://papernotes.org/topics/) · [LLM](https://papernotes.org/topics/llm/) · [多模态 VLM](https://papernotes.org/topics/multimodal_vlm/) · [视觉感知](https://papernotes.org/topics/vision_perception/) · [自动驾驶](https://papernotes.org/topics/autonomous_driving/) · [经典论文深度解读](https://awesome.papernotes.org/)

## 快速开始

不想手动改配置？在 Claude Code、Codex CLI、Copilot、Cursor 等任意 agent 里输入：

> 请参考 [docs/install-with-agent.md](docs/install-with-agent.md)，帮我安装 paper-notes-mcp 这个 MCP server。

agent 会自动完成语料下载、客户端配置和验证。各 MCP 客户端（Claude Code / Codex / VS Code / Cursor / Claude Desktop 等）的手动安装与配置步骤见 [docs/manual-install.md](docs/manual-install.md)。

### 示例调用流

```text
User: 帮我找 3 篇 CVPR 2025 的 GUI Agent 论文，重点看第一篇的方法，再推荐几篇相关工作。

Agent:
  1. search_notes(query="GUI agent", venue="CVPR2025", top_k=3)
     → 返回排序后的论文列表（含 id、venue、keywords、summary、source_url）
  2. get_note(id="CVPR2025/llm_agent/...", sections=["summary", "method"])
     → 返回结构化笔记正文，并保留 canonical papernotes.org 引用链接
  3. find_similar(id="CVPR2025/llm_agent/...", top_k=5)
     → 基于关键词 Jaccard + 同领域加权 + MMR 多样化返回相关论文
```

## 你的 agent 会得到什么

- **检索本地 AI 论文笔记**：覆盖 CVPR、ICCV、NeurIPS、ICML、ICLR、ACL、AAAI、ECCV 等会议。
- **读结构化论文笔记**：按 summary、method、experiments、limitations、related 等 section 返回。
- **按领域和年份筛选**：支持 venue / series、year、area、keywords 等 facet。
- **找相似论文**：基于标题、摘要、人工关键词、领域和 MMR 多样化做相似检索。
- **保留可引用来源**：每条结果都带 `source_url`，agent 可以把答案链接回规范化网页。

### 工具一览

| 工具 | 用途 | 状态 |
|------|------|------|
| `search_notes` | BM25 关键词检索（CJK bigram 分词；venue/series、year、keywords facet、top-k） | ✅ 可用 |
| `get_note` | 按 section 取单篇结构化笔记 | ✅ 可用 |
| `find_similar` | 改进版相似检索（关键词 Jaccard + 领域加权 + MMR 去重） | ✅ 可用 |
| `get_paper_meta` | arXiv ID → 会议、笔记链接和代码链接 | ✅ 可用 |
| `list_papers` | 按 venue/area/录用类型/有无代码浏览论文 | ✅ 需要论文清单 |
| `get_topic_papers` | 按研究领域查看跨会议精选 Top-100 榜单（荣誉/引用/年份综合排序） | ✅ 需要专题数据 |

搜索和相似推荐的结果带有 `id` 和 `language_actual`，可直接作为 `get_note` 的 `id` 和 `lang` 参数，即使论文没有 arXiv ID。论文清单中的 `local_note_zh_id` 和 `local_note_en_id` 表示本地可读笔记；可用 `has_local_note` 和 `has_published_note` 分别筛选本地正文与网站链接。论文清单接入后，`list_papers` 支持浏览和筛选，`get_paper_meta` 也可查找尚无笔记的论文。

## 协议

本项目采用**代码 / 数据 分离的双协议**，两者都需遵守：

- **代码**（`src/paper_notes_mcp/` 除 `data/` 外、`scripts/`、`tests/`）：**MIT**，见 [LICENSE](LICENSE)。
- **语料数据**（通过 GitHub Releases 分发的语料包或本地构建的 `notes_zh/**`、`notes_en/**`、`bm25_notes_*.sqlite3/.json.gz/.json`、`papers_with_notes.jsonl`、`topics.json`）：**CC BY-NC-SA 4.0**（署名 - 非商业性使用 - 相同方式共享），来源 <https://papernotes.org>。见 [LICENSE-DATA](LICENSE-DATA) 与 [src/paper_notes_mcp/data/LICENSE.txt](src/paper_notes_mcp/data/LICENSE.txt)。**禁止用于商业产品**；再分发时请保留每条响应里附带的 `source_url` 字段。

## 相关项目

- [Paper-Notes](https://github.com/zhaoyang97/Paper-Notes) —— 上游论文笔记语料库
- [papers-with-notes](https://github.com/zhaoyang97/papers-with-notes) —— 扁平的论文索引清单

## 参与贡献

非常欢迎提交 Issue 和 Pull Request：

- 遇到 Bug、检索效果问题或希望支持新的工具 / 客户端，请在 [Issues](https://github.com/zhaoyang97/paper-notes-mcp/issues) 反馈。
- 欢迎直接提 PR 改进检索排序、功能、测试或文档，本地开发与提交规范见 [CONTRIBUTING.md](CONTRIBUTING.md)。
