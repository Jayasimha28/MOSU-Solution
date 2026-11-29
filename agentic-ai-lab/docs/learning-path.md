# 🎓 Learning Path

**Goal:** be able to design, build and *explain* local AI agents, from a single tool-calling loop to a multi-agent system that inspects Kubernetes, at ₹0 cost.

See [architecture.md](architecture.md) for how the pieces fit together, and [master-roadmap.md](master-roadmap.md) for the long-term plan, sequence and open security gaps.

## 1. How to learn (method)

```mermaid
flowchart LR
    A[📖 Concept<br/>ChatGPT explains] --> B[⌨️ Build by hand<br/>minimal code, no framework]
    B --> C[🔬 Break it<br/>change prompts, tools, model]
    C --> D[🧱 Rebuild with framework<br/>LangGraph / MCP]
    D --> E[✍️ Explain it<br/>module README in my own words]
    E --> F[✅ Self-check + commit]
```

| Rule | Why |
|---|---|
| **Hand-written first, framework second** | Frameworks hide the loop; you need to see it once |
| **Type the core loop yourself** | Typing it beats reading generated code |
| **One module = one README in your own words** | If you can't write it, you don't understand it yet |
| **Run the self-check questions without AI** | Like the CKA exam: blind recall |
| Claude = setup, repo docs, debugging; ChatGPT = concepts and architecture review | Clear roles; neither builds the whole project |

## 2. Modules

### 01 · Python agent basics ✅ *(Weekend 1, Sunday)*
- **Learn:** chat messages (system/user/assistant/tool), conversation history, tool schemas, `bind_tools`, the tool-call loop, temperature.
- **Build:** local system monitoring agent: *"Check my laptop health and tell me if anything needs attention."*
- **Done when:** the agent picks the right tools by itself, the tools have pytest tests, and ruff is clean.
- **Self-check:**
  1. Who executes the tool: the LLM or my code? How do I know?
  2. What exactly is sent to the model so it knows a tool exists?
  3. What happens if I don't append the tool result back to the messages?
  4. Why does the loop need a max-iterations limit?

### 02 · LangGraph ✅ *(2026-11-30)*
- **Learn:** state, nodes, edges, conditional edges, checkpointing (memory across turns), human-in-the-loop interrupts.
- **Build:** rebuild the 01 agent as a graph; add a "confirm before action" interrupt.
- **Self-check:** map each line of the 01 loop to a node or edge. What does the checkpointer store?

### 03 · RAG with ChromaDB 🔜
- **Learn:** embeddings, chunking, similarity search, grounding answers, citing sources.
- **Build:** Q&A over your own CKA / Portainer notes in this repo.
- **Self-check:** why chunk at all? How does a bad chunk size show up in answers?

### 04 · MCP 🔜
- **Learn:** MCP server vs client, tools/resources/prompts, transports (stdio vs HTTP). **mcp 2.x API** (`MCPServer`).
- **Build:** move the 01 system tools into an MCP server; connect the agent as a client.
- **Self-check:** what does MCP give you that a Python import doesn't?

### 05 · Kubernetes agent 🔜
- **Learn:** least-privilege tools, a read-only ServiceAccount, structured kubectl/API output for LLMs, guarding against hallucinated commands.
- **Build:** *"Why is this pod not running?"* troubleshooting agent against `cka-lab` (read-only).
- **Self-check:** what's the worst thing this agent could do with its current RBAC? Prove it with `kubectl auth can-i`.

### 06 · Multi-agent system 🔜
- **Learn:** supervisor/router pattern, agent hand-off, shared vs private state, when *not* to use multiple agents.
- **Build:** supervisor that routes between the system-monitor, K8s and RAG agents.
- **Self-check:** what does splitting into agents cost (latency, tokens, errors) on a 3B CPU model?

## 3. Progress tracker

| Module | Status | Commit | Notes |
|---|---|---|---|
| 00 Environment | ✅ 2026-11-28 | `dda9ed3` | [setup-log](setup-log.md) |
| 01 Python agent basics | ✅ 2026-11-29 | (this commit) | [module README](../01-python-agent-basics/README.md): 8 failure modes found and fixed, 22 tests |
| 02 LangGraph | ✅ 2026-11-30 | (this commit) | [module README](../02-langgraph/README.md): custom state, memory, freshness, HITL; 11 failure modes |
| 03 RAG | 🔜 | n/a | |
| 04 MCP | 🔜 | n/a | |
| 05 Kubernetes agent | 🔜 | n/a | |
| 06 Multi-agent | 🔜 | n/a | |

## 4. Module README template

Copy this into each module's `README.md`:

```markdown
# <Module name>
## What I built (1 paragraph)
## How it works (diagram or numbered steps, in my words)
## Key concepts I can now explain
## What broke and how I fixed it
## Self-check answers (written without AI)
## Open questions
```
