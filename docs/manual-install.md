# 手动安装与客户端配置

**中文** | [English](manual-install_en.md)

按下面两步完成手动安装；也可以直接让你的 agent 阅读 [install-with-agent.md](install-with-agent.md) 自动完成配置。

> **前置条件**：推荐安装 [uv](https://docs.astral.sh/uv/)（提供 `uvx` 命令）。如不使用 `uv`，也可通过 `pip install papernotes-mcp` 安装，并将下文中的 `uvx papernotes-mcp` 替换为 `papernotes-mcp`。

## 第一步：下载预构建语料（一次性）

Python 包只包含代码，不含语料。运行一次 `--download-data` 会自动从 GitHub Releases 下载并校验 SHA-256，安装到默认缓存目录（macOS/Linux：`~/.cache/paper-notes-mcp/corpus`，Windows：`%LOCALAPPDATA%\paper-notes-mcp\corpus`），无需配置环境变量：

```bash
uvx papernotes-mcp --download-data
uvx papernotes-mcp --check-data
```

> - 如需从 Git 主分支尝鲜，把 `uvx papernotes-mcp` 替换为 `uvx --from git+https://github.com/zhaoyang97/paper-notes-mcp papernotes-mcp`。
> - 如需自定义语料目录或离线自建语料，见 [install-with-agent.md](install-with-agent.md)。

分发包包含中英文 Markdown 和检索索引。没有收录全文的笔记只包含标题、摘要和研究背景；如果请求了本地缺失的章节，`get_note` 会说明并返回对应语言的网站链接。

## 第二步：接入 MCP 客户端

使用 pip 安装时，客户端的 `command` 填写已安装的 `papernotes-mcp` 可执行文件（图形客户端推荐绝对路径），`args` 留空或省略。 Continue 请按其 [MCP 配置指南](https://docs.continue.dev/customize/deep-dives/mcp)接入，不使用下方 JSON 示例。

### Claude Code

```bash
claude mcp add paper-notes -- uvx papernotes-mcp
```

### OpenAI Codex — `~/.codex/config.toml`

```toml
[mcp_servers.paper-notes]
command = "uvx"
args = ["papernotes-mcp"]
```

### GitHub Copilot（VS Code 1.99+）— `.vscode/mcp.json`

VS Code 的 MCP 配置顶层字段名是 `servers`（支持工作区 `.vscode/mcp.json` 或用户级 `mcp.json`）：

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

### Claude Desktop / Cursor / Cline / Gemini CLI / Windsurf

这些客户端使用标准 `mcpServers` 结构，常见配置文件路径：

- **Cursor**：`~/.cursor/mcp.json`（或项目内 `.cursor/mcp.json`）
- **Claude Desktop**：macOS `~/Library/Application Support/Claude/claude_desktop_config.json`；Windows `%APPDATA%\Claude\claude_desktop_config.json`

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

> 若语料存放在非默认目录，只需在对应客户端配置的 `env` 中设置 `PAPER_NOTES_MCP_DATA_DIR="/absolute/path/to/corpus"`。如需直接从 Git 主分支运行，把 `"args": ["papernotes-mcp"]` 替换为 `"args": ["--from", "git+https://github.com/zhaoyang97/paper-notes-mcp", "papernotes-mcp"]`。

## 验证

重启客户端后，搜索一个已知收录的关键词，确认 `search_notes` 返回结果。再用命中的 `id` 和 `language_actual` 调用 `get_note`，确认能读到笔记。

## 升级语料与清理旧缓存

有新版本语料发布时，重新执行即可原子切换至最新版本：

```bash
uvx papernotes-mcp --download-data
```

如需回收旧版本占用的磁盘空间，先停止正在使用该语料的 MCP 客户端和构建、打包任务，再执行：

```bash
uvx papernotes-mcp --prune-data --offline          # 预览可清理项
uvx papernotes-mcp --prune-data --offline --apply  # 确认清理（当前生效版本始终保留）
```
