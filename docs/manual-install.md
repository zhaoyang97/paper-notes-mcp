# 手动安装与客户端配置

**中文** | [English](manual-install_en.md)

按下面两步完成手动安装；也可以直接让你的 agent 阅读 [install-with-agent.md](install-with-agent.md) 自动完成配置。

## 第一步：下载预构建语料（一次性）

Python 包只包含代码，不含语料。运行一次 `--download-data` 会自动从 GitHub Releases 下载并校验 SHA-256，安装到默认缓存目录（macOS/Linux：`~/.cache/paper-notes-mcp/corpus`，Windows：`%LOCALAPPDATA%\paper-notes-mcp\corpus`），无需配置环境变量：

```bash
uvx papernotes-mcp --download-data
uvx papernotes-mcp --check-data
```

> 如需从 Git 主分支尝鲜，把 `uvx papernotes-mcp` 替换为 `uvx --from git+https://github.com/zhaoyang97/paper-notes-mcp papernotes-mcp`。
> 如需自定义语料目录或离线自建语料，见 [install-with-agent.md](install-with-agent.md)。

分发包包含中英文 Markdown 和检索索引。没有收录全文的笔记只包含标题、摘要和研究背景；如果请求了本地缺失的章节，`get_note` 会说明并返回对应语言的网站链接。

## 第二步：接入 MCP 客户端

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

VS Code 的 MCP 配置字段名是 `servers`：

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

### Claude Desktop / Cursor / Cline / Continue / Gemini CLI / Windsurf

这些客户端使用标准 `mcpServers` 结构（如 `claude_desktop_config.json`）：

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

> 若语料存放在非默认目录，只需在对应客户端配置的环境变量中设置 `PAPER_NOTES_MCP_DATA_DIR="/absolute/path/to/corpus"`。如需直接从 Git 主分支运行，把 `"args": ["papernotes-mcp"]` 替换为 `"args": ["--from", "git+https://github.com/zhaoyang97/paper-notes-mcp", "papernotes-mcp"]`。

## 验证

保存配置并重启客户端后，问一句“帮我找几篇 CVPR2026 的 CLIP 后续论文”，如果 agent 能调用 `search_notes`，即表示接入成功。
