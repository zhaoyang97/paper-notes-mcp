# Install paper-notes-mcp (Agent Guide)

[中文](install-with-agent.md) | **English**

This guide is designed for AI agents (Claude Code, Codex CLI, GitHub Copilot, Cursor, etc.). Follow the 4 steps below to install, configure, and verify `paper-notes-mcp`.

> The `papernotes-mcp` package ships code only; search and note retrieval require a local corpus. Always default to downloading the prebuilt corpus from GitHub Releases — do **not** clone the repository or build an index locally unless the user explicitly asks for it.

## Step 1: Check prerequisites

Verify that `uvx` (from [uv](https://docs.astral.sh/uv/)) is available:

```bash
uvx --version
```

- If `uvx` is available, continue to Step 2.
- If `uvx` is missing, ask the user whether to install `uv` or fall back to `pip install papernotes-mcp` (when using `pip`, replace `uvx papernotes-mcp` with `papernotes-mcp` below).

## Step 2: Download and verify the prebuilt corpus

If the PyPI release or official corpus is not yet available, stop here and offer the fixture smoke test in the README instead.

```bash
uvx papernotes-mcp --download-data
uvx papernotes-mcp --check-data
```

The archive is SHA-256 verified and atomically activated in the per-user cache directory (`~/.cache/paper-notes-mcp/corpus` on macOS/Linux, `%LOCALAPPDATA%\paper-notes-mcp\corpus` on Windows). With the default directory, MCP hosts do **not** need `PAPER_NOTES_MCP_DATA_DIR`.

## Step 3: Register the server in the user's MCP host

For a pip install, set the host `command` to the installed `papernotes-mcp` executable (prefer an absolute path for GUI hosts) and omit `args` or leave it empty. For Continue, use its [MCP configuration guide](https://docs.continue.dev/customize/deep-dives/mcp) rather than the JSON snippet below.

Pick the snippet matching the user's host and **preserve any existing MCP server entries**:

- **Claude Code**:

  ```bash
  claude mcp add paper-notes -- uvx papernotes-mcp
  ```

- **OpenAI Codex CLI** (`~/.codex/config.toml`):

  ```toml
  [mcp_servers.paper-notes]
  command = "uvx"
  args = ["papernotes-mcp"]
  ```

- **GitHub Copilot / VS Code 1.99+** (workspace `.vscode/mcp.json` or user `mcp.json`; top-level key is `servers`):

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

- **Claude Desktop / Cursor / Cline / Gemini CLI / Windsurf** (standard `mcpServers` schema, e.g. Cursor `~/.cursor/mcp.json` or Claude Desktop `claude_desktop_config.json`):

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

For additional host details, see [docs/manual-install_en.md](https://github.com/zhaoyang97/paper-notes-mcp/blob/main/docs/manual-install_en.md).

## Step 4: Reload and verify

Ask the user to reload or restart their MCP host, then run a two-call smoke test:

1. Call `search_notes(query="GUI agent", top_k=3)` and verify ranked hits are returned.
2. Pass a hit's `id` and `language_actual` into `get_note(id=..., lang=...)` and verify structured sections are returned.

## Optional & Advanced Usage

Use the following only when the user specifically requests it:

### Download flags

- `--data-dir /path/to/corpus`: install into a custom directory (pass the absolute path via `PAPER_NOTES_MCP_DATA_DIR` in the host's `env` block; GUI hosts do not inherit terminal `export` variables).
- `--corpus-tag <tag>`: download the corpus archive from a specific GitHub Release tag.
- `--corpus-url <url>` + `--corpus-sha256 <hex>`: download from a custom mirror or archive URL.

Verify a custom directory:

```bash
PAPER_NOTES_MCP_DATA_DIR="/absolute/path/to/corpus" uvx papernotes-mcp --check-data
```

### Updating the corpus & reclaiming disk space

Re-run `uvx papernotes-mcp --download-data` to fetch the latest corpus. To remove old generations afterward, first stop MCP hosts and any build/packaging tasks using that corpus, then run:

```bash
uvx papernotes-mcp --prune-data --offline          # preview removable generations
uvx papernotes-mcp --prune-data --offline --apply  # confirm cleanup (active generation is always kept)
```

### Building locally from a Paper-Notes checkout (offline)

Run the commands below from a `paper-notes-mcp` source checkout with its Python dependencies already installed. The build script is not included in the wheel. Build from a local `Paper-Notes/docs` checkout using `--zh-docs` / `--en-docs` (local-only; cannot be packaged for distribution — maintainers should follow [release.md](release.md)):

```bash
python3 scripts/build_index.py \
  --lang zh \
  --zh-docs /path/to/Paper-Notes/docs \
  --out /path/to/corpus
PAPER_NOTES_MCP_DATA_DIR=/path/to/corpus python -m paper_notes_mcp --check-data
```

Set the same absolute `PAPER_NOTES_MCP_DATA_DIR` in the MCP host and use the prepared environment’s `papernotes-mcp` executable to run offline.
