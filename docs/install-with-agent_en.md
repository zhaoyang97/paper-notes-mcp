# Install paper-notes-mcp

[中文](install-with-agent.md) | **English**

The PyPI / GitHub package ships code only; search and note retrieval require a local corpus. Downloading the prebuilt corpus from GitHub Releases is the fastest path. Offline or custom builds are documented below.

## Option 1: Download the prebuilt corpus (Recommended)

```bash
uvx papernotes-mcp --download-data
uvx papernotes-mcp --check-data
```

The archive is verified with SHA-256 and atomically activated in the per-user cache directory (`~/.cache/paper-notes-mcp/corpus` on macOS/Linux, `%LOCALAPPDATA%\paper-notes-mcp\corpus` on Windows), so MCP hosts work without setting `PAPER_NOTES_MCP_DATA_DIR`:

```toml
[mcp_servers.paper-notes]
command = "uvx"
args = ["papernotes-mcp"]
```

Useful flags:

- `--data-dir /path/to/corpus`: install to a custom directory (requires setting `PAPER_NOTES_MCP_DATA_DIR` in your host config).
- `--corpus-tag <tag>`: download the corpus archive from a specific GitHub Release tag.
- `--corpus-url <url>` + `--corpus-sha256 <hex>`: download from a direct mirror or archive URL.

## Option 2: Build locally from a Paper-Notes checkout

Build from any local `Paper-Notes/docs` checkout using `--zh-docs` / `--en-docs`:

```bash
python3 scripts/build_index.py \
  --lang zh \
  --zh-docs /path/to/Paper-Notes/docs \
  --out /path/to/corpus
```

This mode builds a local corpus and cannot be packaged for distribution. Maintainers should follow the [release runbook](release.md).

To reclaim space after updating, stop MCP clients and any build or packaging tasks using that corpus. Preview with `uvx papernotes-mcp --prune-data --offline`, then add `--apply` to confirm. The active generation is always retained.

When using a custom corpus directory, pass its absolute path in the host's MCP process environment (GUI hosts do not inherit terminal `export` variables):

```bash
PAPER_NOTES_MCP_DATA_DIR="/absolute/path/to/corpus" uvx papernotes-mcp --check-data
```

```toml
[mcp_servers.paper-notes]
command = "uvx"
args = ["papernotes-mcp"]

[mcp_servers.paper-notes.env]
PAPER_NOTES_MCP_DATA_DIR = "/absolute/path/to/corpus"
```

Reload the host, search for `GUI agent`, then pass a hit's `id` and `language_actual` into `get_note` as `id` and `lang`. Verify that it returns sections. For host-specific snippets, see [manual-install_en.md](manual-install_en.md).
