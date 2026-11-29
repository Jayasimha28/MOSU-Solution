# 🗺️ Master Roadmap: Personal Agentic AI Platform

**Goal:** a local, zero-cost Personal AI Command Center, built one working component at a time.
**Source:** ChatGPT master plan (2026-11-30), adopted as the long-term roadmap and continued from current progress (no restart).
**Repo:** stays in `MOSU-Solution/agentic-ai-lab/`. A separate repo will be reconsidered only if the platform becomes independently maintainable.

> How I learn and the per-module self-checks: [learning-path.md](learning-path.md) · How the pieces fit: [architecture.md](architecture.md)

## 1. Phases → modules

| Phase (master plan) | Module | Status | Docs |
|---|---|---|---|
| 0 Environment readiness | Weekend 1 setup | ✅ Complete | [setup-log](setup-log.md) |
| 1 Core agent platform | 01 Python agent basics | ✅ Complete · ⚠️ registry and logging partial | [01 README](../01-python-agent-basics/README.md) |
| 2 Agent orchestration | 02 LangGraph | ✅ Complete | [02 README](../02-langgraph/README.md) |
| 3 RAG and knowledge base | 03 RAG | ⏳ In progress (ingestion done) | 03 README *(to come)* |
| 4 MCP integration | 04 MCP | 🔜 | n/a |
| 5 Kubernetes DevOps agent | 05 Kubernetes agent | 🔜 | n/a |
| 6 Multi-agent architecture | 06 Multi-agent system | 🔜 | n/a |
| 7 User interface | 07 UI *(new)* | 🔜 | n/a |
| 8 Additional agents | 08+ *(new)* | 🔜 / 🅿️ | n/a |

> Module numbers are kept stable. **07 UI is built before 06 multi-agent** (see §5).

## 2. Completed vs partial

- ✅ **Complete:** local environment (Ollama, `qwen2.5:3b`, venv); LLM + tools + loop; conversation history; tool-argument validation and error handling; thresholds in code; 22 tests; LangGraph state and reducers; memory (checkpointer + threads); routing; human-in-the-loop approval; data-freshness warnings.
- ⚠️ **Partial:**
  - tool registry: only `execute_tool_call(..., tools_by_name)`
  - logging: `print` only
  - evaluation: unit tests only, no agent or RAG eval
  - RAG: ingestion only (341 chunks, secrets redacted)

## 3. Remaining tasks by module

**03 RAG** *(current)*
1. Retrieval: inspect which chunks come back and their scores.
2. Grounded answers with source references.
3. **Prompt-injection defence** for retrieved text.
4. **Small eval dataset** (question → expected source).
5. Retrieval as a tool for the agent.
6. README.

Sources: Jay's own notes. The official Kubernetes docs are an optional later addition (large download and CPU indexing time).

**04 MCP**
1. System-info MCP server and client.
2. **Reusable tool registry** (allowlisted tools).
3. **Tool execution timeouts.**
4. **Structured logging** to `logs/`.
5. Kubernetes MCP server (read-only).

**05 Kubernetes DevOps agent** *(highest-priority agent)*
1. Read-only tools: `get_nodes`, `get_namespaces`, `get_pods`, `describe_pod`, `get_events`, `get_pod_logs`, `get_resource_usage`.
2. Dedicated ServiceAccount + `view` ClusterRole and a separate kubeconfig.
3. Troubleshooting workflow: identify → inspect → collect evidence → root cause → recommendations → report.
4. **Audit log in Postgres.**
5. No automatic remediation.

**07 UI**
1. Streamlit chat with a FastAPI backend.
2. Visibility of tool calls and logs.
3. Approval requests through `Command(resume=…)`.
4. SQLite → Postgres checkpointer so threads survive restarts.

**06 Multi-agent**
1. Supervisor with **code-first routing**: the LLM is used only for ambiguous requests.
2. DevOps and Research agents (AWS later).
3. Result aggregation and failure handling.
4. Memory separation between agents.

## 4. Security and reliability gaps

| Gap | Master plan § | Module |
|---|---|---|
| Prompt injection in retrieved documents | 7.10 | 03 |
| RAG evaluation | Phase 1/3 | 03 |
| Tool execution timeouts | 7.9 | 04 (before 05) |
| Reusable tool registry, allowlisted tools | 7.4 | 04 |
| Structured logging | Phase 1 | 04 |
| Audit logging (who approved what, when) | 7.7 | 05 |
| Read-only Kubernetes RBAC, separate kubeconfig | 7.5 | 05 |
| Agent evaluation | Phase 1 | 06 |
| Memory separation between agents | 7.11 | 06 |

Already in place: no secrets in git; secrets redacted before indexing; read-only tools by default; argument validation; human approval before changes; Ollama bound to localhost.

## 5. Implementation sequence from here

```mermaid
flowchart LR
    M3[03 RAG<br/>⏳ current] --> M4[04 MCP<br/>+ registry, timeouts, logging]
    M4 --> M5[05 K8s DevOps agent<br/>+ audit log]
    M5 --> M7[07 UI<br/>Streamlit + FastAPI]
    M7 --> M6[06 Multi-agent<br/>supervisor]
    M6 --> M8[08+ more agents]
    M5 -.-> V[Demos + feedback<br/>see §8]
```

**Why UI before multi-agent:** the master plan asks for the UI once the core agent and the Kubernetes workflow are reliable, and an approval UI makes the module 05 agent practical to use. Multi-agent coordination only pays off once there's more than one useful agent.

## 6. Future milestones and parked ideas

- **Future agents, in order:** Learning & Research (grows out of 03) → AWS Architecture (cloud architecture reviews).
- **🅿️ Parked:** Personal Assistant (generic, outside the infrastructure focus).
- **❌ Dropped from this plan:** Home Automation and Financial Research (outside the infrastructure domain).
- **Multi-agent (06)** starts only once there are **two genuinely useful agents** (Kubernetes + AWS). Before that it would be architecture for its own sake.
- **Ideas:** Postgres checkpointer; approval through a web UI; compare LangGraph's prebuilt `ToolNode` with the hand-written nodes; official Kubernetes docs in the RAG index.
- **Persistence plan:** [architecture.md §6](architecture.md).

## 7. Focus: the Kubernetes DevOps agent is the core

Every module before 05 is judged by how well it feeds the Kubernetes troubleshooting agent:
- **03 RAG** → searching runbooks and past incident notes during an investigation.
- **04 MCP** → exposing the tools to other agents and IDEs through a standard protocol.
- **Trustworthy by design:** read-only by default, evidence-based, verdicts by code, approval before actions, honest about stale data.

## 8. Validation with real users

| Milestone | When | Output |
|---|---|---|
| Problem statement (one page): who struggles with what, and why current tools fall short | Before 05 | `docs/problem-statement.md` |
| Demo of the Kubernetes agent to 3–5 infrastructure engineers | After 05 | Structured feedback notes: what they'd use, what's missing, what worries them |
| Decide what to build next based on that feedback | After the demos | Updated roadmap |

## 9. Rules

1. Local-first and zero-cost: no paid APIs, cloud GPUs or extra hardware.
2. Kubernetes access is read-only by default; any change needs explicit human approval.
3. Don't rewrite completed modules unnecessarily; inspect before changing.
4. Keep all existing tests passing and add tests for new work.
5. Update the docs with every change.
6. Nothing is pushed without Jay's approval.
