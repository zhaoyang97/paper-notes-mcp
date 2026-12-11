# 安装 paper-notes-mcp

**中文** | [English](install-with-agent_en.md)

PyPI / GitHub 提供代码包，检索与正文读取需要本地语料。推荐直接下载 GitHub Releases 发布的预构建语料包；如需离线自建或使用自定义目录，可按后文步骤操作。

## 方式一：一键下载预构建语料（推荐）

```bash
uvx papernotes-mcp --download-data
uvx papernotes-mcp --check-data
```

默认安装到用户缓存目录（macOS/Linux：`~/.cache/paper-notes-mcp/corpus`，Windows：`%LOCALAPPDATA%\paper-notes-mcp\corpus`），下载完成后会自动校验 SHA-256 与索引完整性，并通过原子切换生效。之后客户端配置无需设置 `PAPER_NOTES_MCP_DATA_DIR`：

```toml
[mcp_servers.paper-notes]
command = "uvx"
args = ["papernotes-mcp"]
```

常用可选参数：

- `--data-dir /path/to/corpus`: 安装到指定目录（此时需在客户端设置 `PAPER_NOTES_MCP_DATA_DIR`）。
- `--corpus-tag <tag>`: 下载指定 Release 标签的语料包。
- `--corpus-url <url>` + `--corpus-sha256 <hex>`: 从自定义镜像或归档 URL 下载。

## 方式二：从本地笔记仓库自建语料

任何包含 `<venue>/<area>/*.md` 结构的公开 `Paper-Notes/docs` 仓库都可以通过 `--zh-docs` / `--en-docs` 构建：

```bash
python3 scripts/build_index.py \
  --lang zh \
  --zh-docs /path/to/Paper-Notes/docs \
  --out /path/to/corpus
```

此模式构建的是本地语料，不能直接打包发布。维护者请参阅[发布手册](release.md)。

升级后如需回收空间，先停止使用该语料的 MCP 客户端进程及构建、打包任务，再运行 `uvx papernotes-mcp --prune-data --offline` 预览；确认后加 `--apply`。当前 generation 总是保留。

使用自定义语料目录时，请将绝对路径写入 MCP 进程环境（GUI 客户端通常不会继承终端里的 `export`）：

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

重载客户端后，搜索 `GUI agent`，再用一条命中的 `id` 和 `language_actual` 调用 `get_note`。能返回正文即表示安装完成。其他客户端的手动配置示例见 [manual-install.md](manual-install.md)。
