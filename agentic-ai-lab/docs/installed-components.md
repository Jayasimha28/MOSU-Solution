# 📦 Installed Components

Verified on **2026-11-28**.

## System tools

| Component | Version | Location | Installed by this setup? |
|-----------|---------|----------|---------------------------|
| Python | 3.12.3 | `/usr/bin/python3` | No (already present) |
| python3-venv | 3.12.3 | apt | No |
| pip (system) | 24.0 | apt | No (not used, the venv has its own) |
| git | 2.43.0 | `/usr/bin/git` | No |
| curl | 8.5.0 | `/usr/bin/curl` | No |
| jq | 1.7 | `/usr/bin/jq` | No |
| build-essential | 12.10ubuntu1 | apt | No |
| VS Code | 1.148.0 | `/snap/bin/code` | No |
| VS Code Ruff extension | 2026.98.0 | `~/.vscode/extensions` | ✅ Yes |
| **GitHub CLI** | 2.106.0 | `/usr/bin/gh` | ✅ Yes |
| **Ollama** | 0.40.19 | `/usr/local/bin/ollama` | ✅ Yes (replaced the Feb 2026 install) |
| Docker | 29.10.1 | `/usr/bin/docker` | No (untouched) |
| kind | 0.32.0-alpha | `/usr/local/bin/kind` | No (untouched) |

## Ollama

| Item | Value |
|------|-------|
| Binary | `/usr/local/bin/ollama` |
| Libraries | `/usr/local/lib/ollama` (5.1 GB, mostly unused CUDA/ROCm GPU libraries) |
| Service | `/etc/systemd/system/ollama.service` (enabled, starts at boot) |
| Override | `/etc/systemd/system/ollama.service.d/override.conf` → `OLLAMA_HOST=127.0.0.1:11434` 🔒 (was `0.0.0.0` until 2026-11-28) |
| Model store | `/usr/share/ollama/.ollama/models` |
| API | `http://localhost:11434` |
| Group changes | `ollama` user added to `render` and `video`; `jay` added to `ollama` (takes effect at next login) |

### Models

| Model | Size on disk | RAM loaded | Speed (CPU) | Role |
|-------|--------------|------------|-------------|------|
| `qwen2.5:3b` | 1.9 GB | 2.2 GB | about 12 tok/s | ✅ **default**: fast, supports tool calling |
| `qwen2.5:7b` | 4.7 GB | about 5–6 GB (estimated) | about 3–5 tok/s (estimated) | kept from the earlier install, for quality comparison |

### Benchmark: `qwen2.5:3b` (temperature 0, 4096 context, 100% CPU)

| Run | Load | Total | Generated | Speed |
|-----|------|-------|-----------|-------|
| Cold | 4.59 s | 9.57 s | 47 tokens | 11.5 tok/s |
| Warm | 0 s | 3.11 s | 38 tokens | 12.6 tok/s |
| LangChain tool call (`bind_tools`) | n/a | 5.0 s | correct tool and args | n/a |

## Python virtual environment

- **Path:** `agentic-ai-lab/.venv` (972 MB), Python 3.12.3, pip 26.3
- **Top-level pins:** [requirements.txt](../requirements.txt)
- **Full lock (128 packages):** [requirements-lock.txt](../requirements-lock.txt)

| Package | Version | Import verified |
|---------|---------|-----------------|
| langchain | 1.5.2 | ✅ |
| langchain-core | 1.8.5 | ✅ |
| langchain-ollama | 1.2.0 | ✅ `ChatOllama` invoke and tool call |
| langgraph | 1.2.24 | ✅ `StateGraph` |
| chromadb | 1.5.9 | ✅ in-memory collection created |
| mcp | 2.3.0 | ✅ `mcp.server.mcpserver.MCPServer` (v2 API) |
| fastapi | 0.165.0 | ✅ |
| uvicorn | 0.54.0 | ✅ |
| streamlit | 1.67.0 | ✅ |
| pytest | 9.2.0 | ✅ |
| ruff | 0.17.6 | ✅ |
