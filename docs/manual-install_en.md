# Manual Installation & Host Configuration

[中文](manual-install.md) | **English**

Follow the two steps below to install manually, or ask your agent to set it up automatically using [install-with-agent_en.md](install-with-agent_en.md).

> **Prerequisite**: [uv](https://docs.astral.sh/uv/) (provides `uvx`) is recommended. If you prefer `pip`, run `pip install papernotes-mcp` and replace `uvx papernotes-mcp` with `papernotes-mcp` in the commands and configs below.

## Step 1: Download the prebuilt corpus (one-time)

The Python package ships code only. Run `--download-data` once to download, SHA-256 verify, and install the corpus into the default user cache (`~/.cache/paper-notes-mcp/corpus` on macOS/Linux, `%LOCALAPPDATA%\paper-notes-mcp\corpus` on Windows) with no environment variable needed:

```bash
uvx papernotes-mcp --download-data
uvx papernotes-mcp --check-data
```

> - To run from the Git main branch instead of PyPI, replace `uvx papernotes-mcp` with `uvx --from git+https://github.com/zhaoyang97/paper-notes-mcp papernotes-mcp`.
> - For custom directories or building locally from a Paper-Notes checkout, see [install-with-agent_en.md](install-with-agent_en.md).

The release corpus includes Chinese and English Markdown and search indexes. Notes without full offline text contain the title, summary, and background. When a requested section is unavailable locally, `get_note` names it and returns the website link for the edition served.

## Step 2: Configure your MCP host

For a pip install, set the host `command` to the installed `papernotes-mcp` executable (prefer an absolute path for GUI hosts) and omit `args` or leave it empty. For Continue, use its [MCP configuration guide](https://docs.continue.dev/customize/deep-dives/mcp) rather than the JSON snippet below.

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

VS Code uses `servers` as the top-level key (workspace `.vscode/mcp.json` or user-level `mcp.json`):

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

These hosts use the standard `mcpServers` schema. Common config file paths:

- **Cursor**: `~/.cursor/mcp.json` (or `.cursor/mcp.json` per workspace)
- **Claude Desktop**: `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS) or `%APPDATA%\Claude\claude_desktop_config.json` (Windows)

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

Restart the host, search for a keyword known to be in the installed corpus, and check that `search_notes` returns a hit. Pass its `id` and `language_actual` to `get_note` and verify that a note is returned.

## Updating the corpus & reclaiming disk space

Re-run `--download-data` whenever a new corpus release is published:

```bash
uvx papernotes-mcp --download-data
```

To remove older generations afterward, stop all MCP hosts and build or packaging jobs using the corpus, then run:

```bash
uvx papernotes-mcp --prune-data --offline          # preview removable generations
uvx papernotes-mcp --prune-data --offline --apply  # confirm cleanup (active generation is always kept)
```
