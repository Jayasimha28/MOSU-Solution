# 🛠️ Environment Setup

Built on **2026-11-28** (Weekend 1, Saturday).

## 1. Host inspection (baseline)

| Item | Value |
|------|-------|
| OS | Ubuntu 24.04.5 LTS, kernel 6.8.0-151 |
| CPU | AMD Ryzen 5 5600U, 6 cores / 12 threads |
| GPU | Radeon Vega iGPU (Cezanne). **Not supported by ROCm**, so inference runs on the CPU |
| RAM / swap | 22 GiB / 6 GiB, about 12 GiB available with the kind labs, VS Code and Chrome running |
| Disk | 468 GB `/`, about 100 GB free before setup |
| Already present | git, python3 3.12.3, python3-venv, pip, curl, jq, build-essential, VS Code (snap) with the Python extensions, Docker, kind, kubectl |
| Missing | Ollama, GitHub CLI |

## 2. What was installed

```mermaid
flowchart LR
    A[Phase 1<br/>Inspect] --> B[Phase 2<br/>Gap analysis]
    B --> C[Phase 3<br/>Plan + approval]
    C --> D[Phase 4<br/>Install]
    D --> E[Phase 5<br/>Verify]
    E --> F[Phase 6<br/>Docs + report]
```

### 2.1 Python virtual environment (no sudo)

```bash
cd ~/JAY-Latest-Study/Kubernetes-Notes/Jay-Notes/MOSU-Solution/agentic-ai-lab
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/pip install langchain langgraph langchain-ollama langchain-core chromadb \
    fastapi uvicorn streamlit mcp pytest ruff
.venv/bin/pip check            # -> No broken requirements found.
```

To recreate it exactly: `pip install -r requirements-lock.txt`. For the top-level packages only: `pip install -r requirements.txt`.

### 2.2 Ollama (sudo, run by Jay)

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen2.5:3b
```

The installer replaced an older Ollama install from Feb 2026. That install's `override.conf` and its `qwen2.5:7b` model were left in place.

### 2.3 GitHub CLI (sudo, run by Jay)

Installed from GitHub's official apt repository: keyring at `/etc/apt/keyrings/githubcli-archive-keyring.gpg`, apt source at `/etc/apt/sources.list.d/github-cli.list`.

### 2.4 VS Code

Added the `charliermarsh.ruff` extension. The Python, Pylance and debugpy extensions were already installed.

## 3. Daily usage

### Activate the Python environment

```bash
cd ~/JAY-Latest-Study/Kubernetes-Notes/Jay-Notes/MOSU-Solution/agentic-ai-lab
source .venv/bin/activate      # prompt shows (.venv)
deactivate                     # when finished
```

In VS Code, choose **Python: Select Interpreter** → `./agentic-ai-lab/.venv/bin/python`.

### Start / stop Ollama

```bash
systemctl status ollama            # status
sudo systemctl stop ollama         # stop (frees RAM; the service starts again at boot)
sudo systemctl start ollama        # start
sudo systemctl disable --now ollama  # stop and don't start at boot
ollama ps                          # loaded models (a model unloads after 5 min idle)
ollama stop qwen2.5:3b             # unload the model now, keep the service running
```

### Test the model

```bash
ollama run qwen2.5:3b "In one sentence, what is an AI agent?"

curl -s localhost:11434/api/generate \
  -d '{"model":"qwen2.5:3b","prompt":"Say hi","stream":false}' | jq -r .response
```

From Python:

```python
from langchain_ollama import ChatOllama
llm = ChatOllama(model="qwen2.5:3b", temperature=0)
print(llm.invoke("Reply with exactly: LANGCHAIN_OK").content)
```

### Run web apps (port note)

Port **8000 is used by the Portainer container**, so run FastAPI on 8001:

```bash
uvicorn app:app --reload --port 8001
streamlit run app.py               # 8501 is free
```

## 4. Steps that needed manual approval

| Step | Why | Status |
|------|-----|--------|
| Ollama install | sudo, systemd service, new system user | ✅ done by Jay |
| gh install | sudo, new apt source | ✅ done by Jay |
| Ollama bind address | existing `OLLAMA_HOST=0.0.0.0` exposes the API to the LAN | ✅ changed to `127.0.0.1:11434` by Jay, see [troubleshooting](troubleshooting.md#1-ollama-listens-on-all-interfaces) |
| `gh auth login` | interactive browser login | ⏳ Jay |
