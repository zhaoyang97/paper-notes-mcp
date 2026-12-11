# 安装 paper-notes-mcp（Agent 自动安装指南）

**中文** | [English](install-with-agent_en.md)

本文档面向 AI Agent（Claude Code、Codex CLI、GitHub Copilot、Cursor 等），按以下 4 步完成 `paper-notes-mcp` 的安装、配置与验收。

> `papernotes-mcp` 包仅包含代码，检索与正文读取需要本地语料；默认直接从 GitHub Releases 下载预构建语料包，**不要**在未获用户要求时去 clone 仓库或自行构建索引。

## 第 1 步：检查运行环境

确认本机可用 `uvx`（来自 [uv](https://docs.astral.sh/uv/)）：

```bash
uvx --version
```

- 如果 `uvx` 可用，直接进入第 2 步。
- 如果 `uvx` 不可用，先询问用户是安装 `uv`，还是改用 `pip install papernotes-mcp`（改用 `pip` 时，将下文所有 `uvx papernotes-mcp` 替换为 `papernotes-mcp`）。

## 第 2 步：下载并校验预构建语料

如果 PyPI 包或官方语料尚未发布，请停止安装，改为推荐 README 中的测试数据试跑。

```bash
uvx papernotes-mcp --download-data
uvx papernotes-mcp --check-data
```

默认安装到用户缓存目录（macOS/Linux：`~/.cache/paper-notes-mcp/corpus`，Windows：`%LOCALAPPDATA%\paper-notes-mcp\corpus`），下载后自动校验 SHA-256 与索引完整性，并通过原子切换生效。使用默认目录时，后续客户端配置**无需**设置 `PAPER_NOTES_MCP_DATA_DIR`。

## 第 3 步：写入当前 MCP 客户端配置

使用 pip 安装时，客户端的 `command` 填写已安装的 `papernotes-mcp` 可执行文件（图形客户端推荐绝对路径），`args` 留空或省略。 Continue 请按其 [MCP 配置指南](https://docs.continue.dev/customize/deep-dives/mcp)接入，不使用下方 JSON 示例。

根据用户当前使用的客户端选择对应方式，**不要覆盖用户已有的其他 MCP server 配置**：

- **Claude Code**：

  ```bash
  claude mcp add paper-notes -- uvx papernotes-mcp
  ```

- **OpenAI Codex CLI**（`~/.codex/config.toml`）：

  ```toml
  [mcp_servers.paper-notes]
  command = "uvx"
  args = ["papernotes-mcp"]
  ```

- **GitHub Copilot / VS Code 1.99+**（工作区 `.vscode/mcp.json` 或用户级 `mcp.json`，顶层键名为 `servers`）：

  ```jsonc
  {
    "servers": {
      "paper-notes": {
        "type": "stdio",
        "command": "uvx",
        "args": ["papernotes-mcp"]
      }
    }
  }
  ```

- **Claude Desktop / Cursor / Cline / Gemini CLI / Windsurf**（标准 `mcpServers` 结构，如 Cursor `~/.cursor/mcp.json`、Claude Desktop `claude_desktop_config.json`）：

  ```jsonc
  {
    "mcpServers": {
      "paper-notes": {
        "command": "uvx",
        "args": ["papernotes-mcp"]
      }
    }
  }
  ```

更多客户端说明见 [docs/manual-install.md](https://github.com/zhaoyang97/paper-notes-mcp/blob/main/docs/manual-install.md)。

## 第 4 步：重载并验收

提示用户重载或重启 MCP 客户端，然后执行两步冒烟测试：

1. 调用 `search_notes(query="GUI agent", top_k=3)`，确认返回排序后的论文列表。
2. 取一条命中的 `id` 和 `language_actual`，调用 `get_note(id=..., lang=...)`，确认能返回结构化笔记内容。

## 可选与高级用法

仅在用户明确提出以下需求时使用：

### 常用下载参数

- `--data-dir /path/to/corpus`：安装到自定义目录（需在客户端进程 `env` 中写入绝对路径 `PAPER_NOTES_MCP_DATA_DIR`，GUI 客户端不会继承终端 `export`）。
- `--corpus-tag <tag>`：下载指定 GitHub Release 标签的语料包。
- `--corpus-url <url>` + `--corpus-sha256 <hex>`：从自定义镜像或归档 URL 下载。

校验自定义目录：

```bash
PAPER_NOTES_MCP_DATA_DIR="/absolute/path/to/corpus" uvx papernotes-mcp --check-data
```

### 升级语料与清理旧缓存

重新运行 `uvx papernotes-mcp --download-data` 即可拉取最新语料。升级后如需回收旧版本空间，先停止正在使用该语料的 MCP 客户端进程及构建/打包任务，再执行：

```bash
uvx papernotes-mcp --prune-data --offline          # 预览可清理项
uvx papernotes-mcp --prune-data --offline --apply  # 确认清理（当前生效版本始终保留）
```

### 从本地笔记仓库自建语料（离线）

请在 `paper-notes-mcp` 源码目录运行以下命令，并事先安装好 Python 依赖；wheel 不包含构建脚本。任何包含 `<venue>/<area>/*.md` 结构的公开 `Paper-Notes/docs` 仓库都可以通过 `--zh-docs` / `--en-docs` 构建本地语料（不能直接打包发布；维护者发布流程见 [release.md](release.md)）：

```bash
python3 scripts/build_index.py \
  --lang zh \
  --zh-docs /path/to/Paper-Notes/docs \
  --out /path/to/corpus
PAPER_NOTES_MCP_DATA_DIR=/path/to/corpus python -m paper_notes_mcp --check-data
```

在 MCP 客户端配置同一个绝对路径 `PAPER_NOTES_MCP_DATA_DIR`，并用已准备好的环境中的 `papernotes-mcp` 可执行文件离线启动。
