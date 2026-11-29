# 🤖 Agentic AI Lab

Zero-cost, fully local Agentic AI learning lab on a Lenovo ThinkPad E14 Gen 3 (Ryzen 5 5600U, 22 GB RAM, Ubuntu 24.04).

- **LLM runtime:** Ollama 0.40.19 (CPU inference)
- **Default model:** `qwen2.5:3b`, about 12 tokens/s, 2.2 GB RAM while loaded
- **Stack:** LangChain · LangGraph · ChromaDB · MCP · FastAPI · Streamlit
- **Cost:** ₹0. No paid APIs, all inference runs locally

## 🚀 Quick start

```bash
cd ~/JAY-Latest-Study/Kubernetes-Notes/Jay-Notes/MOSU-Solution/agentic-ai-lab
source .venv/bin/activate
systemctl is-active ollama          # expect: active
ollama run qwen2.5:3b "hello"       # smoke test
```

## 🗺️ Roadmap

| # | Folder | Topic | Status |
|---|--------|-------|--------|
| 01 | [01-python-agent-basics/](01-python-agent-basics/) | LLM + Python tools: system monitoring agent | ⏳ Weekend 1 Sunday |
| 02 | [02-langgraph/](02-langgraph/) | Stateful agent graphs | 🔜 |
| 03 | [03-rag/](03-rag/) | Retrieval-augmented generation with ChromaDB | 🔜 |
| 04 | [04-mcp/](04-mcp/) | Model Context Protocol servers/clients (mcp 2.x) | 🔜 |
| 05 | [05-kubernetes-agent/](05-kubernetes-agent/) | Read-only agent over a kind cluster | 🔜 |
| 06 | [06-multi-agent-system/](06-multi-agent-system/) | Multi-agent orchestration | 🔜 |

Other folders: `experiments/` (scratch work), `datasets/` (input data), `logs/` (git-ignored), `tests/` (pytest).

## 📚 Docs

- [Master roadmap](docs/master-roadmap.md): long-term plan (phases → modules), status, security gaps and sequence
- [Architecture](docs/architecture.md): what we're building and how it grows from 01 to 06
- [Learning path](docs/learning-path.md): learning method, per-module goals, self-checks and progress tracker
- [Setup log](docs/setup-log.md): phase-by-phase record of the Weekend 1 setup
- [Environment setup](docs/environment-setup.md): how the environment was built and how to use it
- [Installed components](docs/installed-components.md): versions and file locations
- [Troubleshooting](docs/troubleshooting.md): known issues and fixes
- [Weekend plan](docs/weekend-plan.md): Weekend 1 milestones

## 🔒 Ground rules

- Python packages are installed in `.venv` only, never globally.
- No secrets in git (`.env`, kubeconfig and keys are covered by [.gitignore](.gitignore)).
- The existing labs (`cka-lab`, `portainer-lab`, Talos) are never modified by this lab.
