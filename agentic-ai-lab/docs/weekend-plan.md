# 📅 Weekend 1 Plan: Agentic AI Lab

```mermaid
flowchart LR
    S1[🛠️ Sat<br/>Environment ready] --> S2[🤖 Sun<br/>First local agent] --> S3[📤 End<br/>Commit + docs on GitHub]
```

## 🛠️ Milestone 1: Saturday, environment setup ✅

- [x] Inspect the Ubuntu environment
- [x] Python venv and dependencies (`requirements.txt`, `requirements-lock.txt`)
- [x] Install Ollama 0.40.19
- [x] Download and test `qwen2.5:3b` (about 12 tok/s, 2.2 GB RAM, tool calling works)
- [x] VS Code (Ruff extension) and Git verified, gh installed
- [x] Verify all components; Docker and the kind labs unchanged
- [x] Ollama bind address limited to `127.0.0.1:11434`
- [x] `gh auth login` (completed by Jay)

## 🤖 Milestone 2: Sunday, first AI application ✅

Project: **Local AI system monitoring agent** in [01-python-agent-basics/](../01-python-agent-basics/)

| Step | Concept learned |
|------|-----------------|
| 1. Plain chat with `ChatOllama` | LLM invocation |
| 2. Conversation history (message list) | State / memory |
| 3. Python tools: CPU, RAM, disk (`psutil` / `shutil`) | Tool definition |
| 4. `bind_tools` + tool-call loop | **Decision-making**: the LLM picks the tools |
| 5. Feed the tool results back and generate a report | Execution → results |
| 6. pytest for the tools, ruff clean | Engineering hygiene |

Target prompt: *"Check my laptop health and tell me if anything needs attention."*

**Result:** all 6 steps done, plus Step 5 hardening: thresholds in code, safe tool execution, a scope rule, and numbers printed by code. 8 failure modes were found by experiment and fixed; 22 pytest tests pass. `psutil==7.2.2` is pinned. Details are in the [module README](../01-python-agent-basics/README.md).

## 📤 Milestone 3: end of weekend

- [ ] Code and notes committed to the `MOSU-Solution` repo (after Jay reviews them)
- [x] Self-check answers in the module README confirmed by Jay
- [ ] Be able to explain every tool, prompt and loop iteration without AI help
