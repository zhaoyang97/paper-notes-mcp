# Manual Installation & Host Configuration

[中文](manual-install.md) | **English**

Follow the two steps below to install manually, or ask your agent to set it up automatically using [install-with-agent_en.md](install-with-agent_en.md).

## Step 1: Download the prebuilt corpus (one-time)

The Python package ships code only. Run `--download-data` once to download, SHA-256 verify, and install the corpus into the default user cache (`~/.cache/paper-notes-mcp/corpus` on macOS/Linux, `%LOCALAPPDATA%\paper-notes-mcp\corpus` on Windows) with no environment variable needed:

```bash
uvx papernotes-mcp --download-data
uvx papernotes-mcp --check-data
```

> To run from the Git main branch instead of PyPI, replace `uvx papernotes-mcp` with `uvx --from git+https://github.com/zhaoyang97/paper-notes-mcp papernotes-mcp`.
> For custom directories or building locally from a Paper-Notes checkout, see [install-with-agent_en.md](install-with-agent_en.md).

The release corpus includes Chinese and English Markdown and search indexes. Notes without full offline text contain the title, summary, and background. When a requested section is unavailable locally, `get_note` names it and returns the website link for the edition served.

## Step 2: Configure your MCP host

### Claude Code

```bash
claude mcp add paper-notes -- uvx papernotes-mcp
```

### OpenAI Codex CLI — `~/.codex/config.toml`

```toml
[mcp_servers.paper-notes]
command = "uvx"
args = ["papernotes-mcp"]
```

### GitHub Copilot (VS Code 1.99+) — `.vscode/mcp.json`

VS Code uses `servers` as the top-level key:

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

These hosts use the standard `mcpServers` schema (for example, `claude_desktop_config.json`):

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

> If you store the corpus outside the default cache directory, pass `PAPER_NOTES_MCP_DATA_DIR="/absolute/path/to/corpus"` in your host's `env` block. To run from the Git main branch instead of PyPI, replace `"args": ["papernotes-mcp"]` with `"args": ["--from", "git+https://github.com/zhaoyang97/paper-notes-mcp", "papernotes-mcp"]`.

## Verify

Save the config and restart your host, then ask: "Find 3 CVPR 2026 papers extending CLIP." If the agent calls `search_notes`, the server is ready.
