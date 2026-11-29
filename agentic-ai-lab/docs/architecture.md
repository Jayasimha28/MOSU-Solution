# 🏗️ Lab Architecture

What we are building, how the pieces fit together, and how the architecture grows across modules 01 to 06.

## 1. The core idea

An **agent** is a loop around an LLM: the model decides what to do next, your code does it, and the result goes back to the model until it can answer.

> **LLM + Tools + Decision-making + Execution + Results**

```mermaid
flowchart LR
    U[👤 User request] --> A[🤖 Agent loop<br/>your Python code]
    A -->|messages + tool schemas| L[🧠 LLM<br/>qwen2.5:3b via Ollama]
    L -->|decision: call tool X with args| A
    A -->|execute| T[🔧 Tools<br/>Python functions]
    T -->|result| A
    L -->|decision: final answer| R[📄 Report to user]
```

The LLM **never runs anything itself**. It only returns text or a structured *tool call request*. Your code decides whether to execute it. That boundary is where safety, logging and testing live.

## 2. Layered view of the lab

```mermaid
flowchart TB
    subgraph L4[Layer 4: Interfaces]
        CLI[CLI scripts]
        API[FastAPI :8001]
        UI[Streamlit :8501]
    end
    subgraph L3[Layer 3: Agent logic, your code in 01-06]
        LOOP[Agent loop / LangGraph graph]
        TOOLS[Tools: system, kubectl, files]
        MEM[Conversation memory]
    end
    subgraph L2[Layer 2: Frameworks, .venv]
        LC[LangChain + langchain-ollama]
        LG[LangGraph]
        CH[ChromaDB]
        MCP[MCP SDK 2.x]
    end
    subgraph L1[Layer 1: Model runtime]
        OL[Ollama service<br/>127.0.0.1:11434]
        M1[qwen2.5:3b default]
        M2[qwen2.5:7b comparison]
    end
    subgraph L0[Layer 0: Host, ThinkPad E14]
        CPU[Ryzen 5 5600U, CPU inference]
        K[kind: cka-lab / portainer-lab<br/>read-only targets]
    end
    L4 --> L3 --> L2 --> L1 --> L0
    TOOLS -.read-only.-> K
```

| Layer | Component | Role | Used from module |
|---|---|---|---|
| 1 | **Ollama** | Runs the model locally; HTTP API on localhost only | 01 |
| 1 | **qwen2.5:3b** | The "brain": understands requests, chooses tools, writes the report | 01 |
| 2 | **langchain-ollama / langchain-core** | Python wrapper for the model: messages, `@tool`, `bind_tools` | 01 |
| 2 | **LangGraph** | Agent as an explicit state machine (nodes, edges, state) instead of a hand-written loop | 02 |
| 2 | **ChromaDB** | Vector store: find relevant documents for retrieval-augmented generation (RAG) | 03 |
| 2 | **MCP** | Standard protocol for exposing tools to any agent; tools live in a separate server process | 04 |
| 4 | **FastAPI / Streamlit** | Turn an agent into an API or a web UI | 02+ |
| 3 | **pytest / ruff** | Test tools deterministically; keep code clean | all |

## 3. Sunday's target: system monitoring agent (module 01)

```mermaid
sequenceDiagram
    actor Jay
    participant Agent as agent.py (loop)
    participant LLM as qwen2.5:3b
    participant Tools as tools.py (psutil)
    Jay->>Agent: "Check my laptop health"
    Agent->>LLM: system prompt + question + tool schemas
    LLM-->>Agent: tool_calls: get_cpu(), get_memory(), get_disk("/")
    Agent->>Tools: execute each call
    Tools-->>Agent: {"cpu_percent": 23, ...}
    Agent->>LLM: tool results (ToolMessage)
    LLM-->>Agent: final text, no more tool calls
    Agent-->>Jay: Health report + what needs attention
```

Planned files:

```
01-python-agent-basics/
├── tools.py      # pure Python functions: CPU, RAM, disk (unit-testable, no LLM)
├── agent.py      # the loop: invoke → tool_calls? → execute → append → repeat
├── chat.py       # conversation history without tools (step 1-2)
└── README.md     # what I learned, in my own words
tests/test_tools.py
```

**Design rules:**
- Tools are **read-only** and return small JSON-friendly dicts (a small model handles short inputs better).
- The loop has a **max-iterations guard** (for example 5) so a confused model can't loop forever.
- **Facts come from tools; judgement comes from the LLM.** Never let the model guess a number.

## 4. How the architecture evolves (01 → 06)

```mermaid
flowchart LR
    M1[01 Basics<br/>hand-written loop<br/>local tools] --> M2[02 LangGraph<br/>loop becomes a graph<br/>state + checkpoints]
    M2 --> M3[03 RAG<br/>+ ChromaDB knowledge<br/>retrieve then answer]
    M3 --> M4[04 MCP<br/>tools move to a<br/>separate MCP server]
    M4 --> M5[05 K8s agent<br/>tools = read-only<br/>kubectl on kind]
    M5 --> M6[06 Multi-agent<br/>supervisor routes to<br/>specialist agents]
```

| Module | What changes architecturally | New question it answers |
|---|---|---|
| 01 | LLM + tools + loop, all in one process | How does an LLM "use" a tool? |
| 02 | Loop → explicit graph with typed state | How do I control, branch and resume agent flow? |
| 03 | + knowledge store (embeddings → vector search) | How does an agent answer from my documents? |
| 04 | Tools decoupled behind a protocol | How do tools become reusable across agents? |
| 05 | Tools touch real infrastructure | How do I give an agent safe, limited power? |
| 06 | Several agents with distinct roles | When is one agent not enough? |

## 5. Guardrails (apply to every module)

| Guardrail | Why |
|---|---|
| Ollama bound to `127.0.0.1` | No unauthenticated LAN access |
| Read-only tools first; any write tool needs explicit human confirmation | The LLM can choose wrong arguments |
| **Module 05:** dedicated ServiceAccount + `view` ClusterRole, separate kubeconfig, never `cluster-admin` | Least privilege (same RBAC skills as CKA week 6) |
| Never put secrets, kubeconfig or tokens in prompts, logs or git | The model and logs are not secret stores |
| Log every tool call (name, args, result size) to `logs/` | Debugging and auditing agent decisions |
| Max-iterations / timeout on every loop | Small models can loop |

## 6. Persistence plan (decided 2026-11-30)

Add each store only when a module gives it a concrete reason.

| Data | Store | When | Notes |
|---|---|---|---|
| Document embeddings | **ChromaDB** (local folder, no server) | Module 03 (RAG) | `chroma_db/` is git-ignored |
| Conversation checkpoints / paused approvals | `InMemorySaver` → **SQLite** → **Postgres** | When a web UI needs threads to survive restarts | Swapping the checkpointer leaves the graph code unchanged |
| Approval audit log (who approved what, when) | **Postgres** | Module 05 (actions on a real cluster) | |

**Postgres = the existing local PG 18 on `:5432`**, with a dedicated role and database for this project (`agentic_lab` / `agentic_lab`), following the role-and-DB-per-project pattern. No new server or container.
