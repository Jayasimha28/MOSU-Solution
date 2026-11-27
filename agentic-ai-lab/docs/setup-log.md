# 📝 Setup Log: Weekend 1, Saturday (2026-11-28)

What happened in each phase, including the decisions and surprises along the way.

```mermaid
flowchart LR
    P1[✅ P1 Inspect] --> P2[✅ P2 Gaps] --> P3[✅ P3 Plan + approval] --> P4[✅ P4 Install] --> P5[✅ P5 Verify] --> P6[✅ P6 Docs + report]
```

## ✅ Phase 1: Inspect the system (read-only)

| Check | Finding |
|---|---|
| OS / kernel | Ubuntu 24.04.5, 6.8.0-151 |
| CPU / GPU | Ryzen 5 5600U (6C/12T); Radeon Vega iGPU, **not ROCm-capable**, so CPU inference |
| RAM | 22 GiB, about 12 GiB available (kind labs, VS Code and Chrome running), swap unused |
| Disk | 100 GB free on `/` (78% used) |
| Tools present | git 2.43, Python 3.12.3 + venv, pip 24.0, curl, jq, build-essential, VS Code 1.148 (Python/Pylance/debugpy extensions) |
| Docker / kind | Docker 29.10.1; clusters `cka-lab` and `portainer-lab`; Portainer container running |
| Libvirt | no VMs defined (Talos lab not running) |
| Ports | **8000 used by Portainer**; 11434 and 8501 free |
| sudo | needs a password, so Claude can't run sudo |

## ✅ Phase 2: Missing prerequisites

- ❌ Ollama: not installed (it turned out an older install had been removed but left files behind, see Phase 4)
- ❌ GitHub CLI (`gh`): not installed
- ➖ VS Code Ruff extension: optional
- ✅ Everything else already present, so no apt installs were needed for Python or build tools

## ✅ Phase 3: Plan, risks and decisions

| Decision | Options | Jay chose |
|---|---|---|
| Ollama install | Official script + systemd / user-local tarball | **Official script + systemd** |
| gh install | GitHub apt repo / Ubuntu archive (2.45) / skip | **GitHub official apt repo** |
| VS Code Ruff extension | yes / no | **Yes** |
| Workspace location | `~/agentic-ai-lab` (brief) | **`MOSU-Solution/agentic-ai-lab`** (Jay redirected) |

Risks identified: system-level Ollama service, an unused ROCm download (about 1–2 GB), port 8000 conflict, sudo needing a password.

Consequence of the location change: the lab is tracked by the existing `MOSU-Solution` repo, so **no nested `git init`**.

## ✅ Phase 4: Install

| Step | Who | Result | Notes |
|---|---|---|---|
| Create folders + `.venv` | Claude | ✅ | pip upgraded to 26.3 inside the venv |
| VS Code Ruff extension | Claude | ✅ v2026.98.0 | |
| `pip install` (11 packages) | Claude | ✅ | `pip check` clean; venv 972 MB |
| `.gitignore`, `requirements.txt`, `requirements-lock.txt` | Claude | ✅ | top-level pins + 128-package lock |
| gh install | Jay | ✅ gh 2.106.0 | **The first attempt with Claude Code's `!` prefix silently failed**: sudo can't prompt for a password there. Re-ran it in a real terminal. |
| Ollama install | Jay | ✅ 0.40.19 | Took a long time: about 2.5 GB main bundle (incl. CUDA libraries) **plus the ROCm bundle**, because an AMD GPU was detected |
| `ollama pull qwen2.5:3b` | Claude | ✅ 1.9 GB | |

### 🔍 Discoveries during Phase 4
1. **An earlier Ollama install (2026-02-22)** existed. The installer printed "Cleaning up old version".
2. Its drop-in `/etc/systemd/system/ollama.service.d/override.conf` sets **`OLLAMA_HOST=0.0.0.0`**, so the API is reachable from the LAN with no authentication. The installer's "available at 127.0.0.1" message is misleading; `ss` shows `*:11434`. **Changed to `127.0.0.1:11434` after Jay's review (see Open items).**
3. The old model **`qwen2.5:7b` (4.7 GB)** survived the reinstall and was kept, for quality comparison.
4. **mcp 2.x** renamed `FastMCP` to `MCPServer`, so v1 tutorial imports fail.

## ✅ Phase 5: Verify

| # | Component | Result |
|---|---|---|
| 1–3 | Python / pip / venv | ✅ 3.12.3 / 26.3 / activates |
| 4–5 | Ollama version / service | ✅ 0.40.19 / active, enabled |
| 6 | Models | ✅ `qwen2.5:3b`, `qwen2.5:7b` |
| 7 | Inference | ✅ cold 9.6 s (4.6 s load), warm 3.1 s, **11.5–12.6 tok/s**, 2.2 GB RAM, 100% CPU |
| 8–9 | LangChain / LangGraph | ✅ `ChatOllama` invoke 0.7 s; `bind_tools` tool call correct in 5.0 s; `StateGraph` imports |
| 10 | ChromaDB | ✅ in-memory collection created |
| 11 | MCP | ✅ via the v2 API (`mcp.server.mcpserver`) |
| 12–13 | FastAPI / Streamlit | ✅ imports |
| 14–15 | Docker / kind | ✅ unchanged: same 6 containers, both clusters, context `kind-portainer-lab` |
| 16 | Git / gh | ✅ identity set; gh **not logged in**; remote is HTTPS + credential cache; SSH key not on GitHub |

## ✅ Phase 6: Docs and report

Created: [README](../README.md), [environment-setup](environment-setup.md), [installed-components](installed-components.md), [troubleshooting](troubleshooting.md), [weekend-plan](weekend-plan.md) and this log.

## ⏳ Open items

- [x] Ollama bind address changed `0.0.0.0` → `127.0.0.1:11434` (Jay, 2026-11-28). Verified: `ss` shows `127.0.0.1:11434`, localhost OK, LAN IP `192.168.0.11:11434` refused, models intact. There were 0 active connections before the change, so nothing broke.
- [ ] `gh auth login` + `gh auth setup-git`
- [ ] Review and commit the lab files
- [ ] Optional: remove the unused CUDA/ROCm libraries (about 3+ GB)
