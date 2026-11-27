# 🩺 Troubleshooting

## 1. Ollama listens on all interfaces

> ✅ **Resolved on 2026-11-28.** Ollama is now bound to `127.0.0.1:11434`. This section is kept for reference, for example if a reinstall or someone else's change brings `0.0.0.0` back.

**Symptom:** `ss -ltn | grep 11434` shows `*:11434`, even though the installer printed "available at 127.0.0.1:11434".

**Cause:** an earlier Ollama install (Feb 2026) left `/etc/systemd/system/ollama.service.d/override.conf` containing `OLLAMA_HOST=0.0.0.0`. The Ollama API has **no authentication**, so any device on the same network can run or pull models on this machine.

**Fix (only if containers or pods don't need to reach Ollama):**

```bash
sudo sed -i 's/OLLAMA_HOST=0.0.0.0/OLLAMA_HOST=127.0.0.1:11434/' /etc/systemd/system/ollama.service.d/override.conf
sudo systemctl daemon-reload && sudo systemctl restart ollama
ss -ltn | grep 11434      # expect 127.0.0.1:11434
```

If a kind pod or a Docker container does need Ollama later, bind to the Docker bridge IP (for example `172.17.0.1`) rather than `0.0.0.0`.

## 2. `ModuleNotFoundError: No module named 'mcp.server.fastmcp'`

**Cause:** mcp **2.x** renamed `FastMCP` to `MCPServer`. Most tutorials and ChatGPT answers still show v1 code.

**Fix:** use `from mcp.server.mcpserver import MCPServer` (see the [v2 migration guide](https://py.sdk.modelcontextprotocol.io/v2/migration/#fastmcp-renamed-to-mcpserver)), or, for v1-only course material, pin it inside the venv:

```bash
pip install "mcp<2"
```

## 3. FastAPI / uvicorn: `address already in use` on port 8000

**Cause:** the Portainer container publishes port 8000 (its Edge tunnel).

**Fix:** `uvicorn app:app --port 8001`. Do **not** stop Portainer.

## 4. Ollama runs on the CPU only (`ollama ps` → `100% CPU`)

**Expected.** The Radeon Vega iGPU (gfx90c) isn't supported by ROCm. The installer still downloaded the CUDA and ROCm libraries (about 3+ GB in `/usr/local/lib/ollama`). Optional cleanup (needs approval; a reinstall brings them back):

```bash
sudo rm -rf /usr/local/lib/ollama/cuda_v12 /usr/local/lib/ollama/cuda_v13 /usr/local/lib/ollama/rocm
```

## 5. First response is slow (about 5–10 s)

**Cause:** a cold model load (about 4.6 s). The model unloads after 5 minutes idle.

**Fix:** warm it up with `ollama run qwen2.5:3b ""`, or keep it loaded longer by passing `keep_alive="30m"` (in a request or to `ChatOllama`).

## 6. `sudo` fails when run from Claude Code's `!` prefix

**Cause:** the `!` shell can't prompt for a password.

**Fix:** run sudo commands in a normal terminal (VS Code: <kbd>Ctrl</kbd>+<kbd>`</kbd>).

## 7. `git push` asks for credentials again

**Cause:** the remote uses HTTPS with `credential.helper cache` (credentials expire), and the SSH key isn't registered with GitHub.

**Fix:** `gh auth login` (GitHub.com → HTTPS → browser login), then `gh auth setup-git`.

## 8. Running low on memory

The cka-lab and portainer-lab kind clusters plus VS Code and Chrome use about 10 GB. Before loading `qwen2.5:7b`, check `free -h`, and unload models with `ollama stop <model>` when you're done.
