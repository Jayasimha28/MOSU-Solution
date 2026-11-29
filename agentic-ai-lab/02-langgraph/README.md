# 02 · LangGraph: the monitoring agent as a graph

> 2026-11-30 · LangGraph 1.2.24 · `qwen2.5:3b` · reuses `tools.py` and `execute_tool_call` from [module 01](../01-python-agent-basics/README.md)

## 🎯 What I built

Rebuilt the module 01 agent as an explicit LangGraph graph, then added what a plain loop can't do cleanly:
custom state, memory across turns (checkpointer + threads), data-freshness warnings, a code-only shortcut when everything is ok,
and **human-in-the-loop approval** before the agent's first tool that changes something (deleting old files in a sandbox).

## 🕸️ Final graph ([step5_hitl.py](step5_hitl.py))

```mermaid
flowchart LR
    S([START]) --> L[llm]
    L -.->|no tool_calls| E([END])
    L -.->|safe tools| T[tools]
    L -.->|clean_cache requested| A[approve<br/>✋ interrupt]
    A -.->|yes| T
    A -.->|no / invalid| L
    T -.->|something to explain| L
    T -.->|health all ok| OK[all_ok] --> E
```

## 📁 Files

| File | Step | What it adds |
|---|---|---|
| `step1_graph.py` | 1 | The 01 loop as nodes (`llm`, `tools`) + a conditional edge |
| `step2_custom_state.py` | 2 | `HealthState` with a `results` field + reducer; `GraphRecursionError` handled |
| `step3_memory.py` | 3 | `InMemorySaver` checkpointer, `thread_id`, chat loop; `merge_or_reset` reducer |
| `step4_freshness.py` | 4 | `measured_at` timestamps + freshness note (4); verdict by code (4b); `all_ok` shortcut node (4c) |
| `step5_hitl.py` | 5 | `interrupt()` approval before `clean_cache`; code rejects invalid requests (5b) |

```bash
python 02-langgraph/step5_hitl.py      # sandbox: experiments/scratch/hitl-sandbox (git-ignored, recreated on start)
```

## 🧠 Key concepts I can now explain

| Concept | In one line |
|---|---|
| **State** | One shared dict that flows through every node, and the *only* channel between nodes and out of `invoke()` |
| **Node** | A function `state → update`; it returns only what changes |
| **Edge / conditional edge** | Fixed arrow / a router function that picks the next node. In the diagram, solid = fixed, dotted = decision |
| **Reducer** | How an update combines with the existing value: `add_messages` appends, `operator.or_` merges, none = overwrite |
| **`recursion_limit`** | Counts node runs **including `__start__`**: a health check needs 4. It **raises** `GraphRecursionError` |
| **Checkpointer + `thread_id`** | Saves the whole state after every step; each `invoke` sends only the new message |
| **`interrupt()` / `Command(resume=…)`** | Pause the graph and save state; resume later with a human's answer. Requires a checkpointer |

## 🐛 What broke and how I fixed it

| # | Failure | Found by | Fix |
|---|---|---|---|
| 1 | `recursion_limit=3` failed for a 3-node path; the real unit includes `__start__` | Experiment A + a measured toy graph | Use headroom (10); measure framework behaviour, don't assume it |
| 2 | Hitting the limit **raised** an exception instead of returning a message | Experiment A | `ask()` catches `GraphRecursionError` |
| 3 | A router that always returned `END` failed silently, and the diagram still looked right | Experiment C | Diagrams show what's *possible*; routers need tests |
| 4 | The 📊 numbers disappeared: nodes don't share local variables | Step 1 | Custom state field `results` |
| 5 | Without a reducer, a 2nd tools round would **overwrite** results (latent, untestable by chance) | Experiment D | `Annotated[dict, reducer]`, by design |
| 6 | With memory, `results` **persisted across turns**, so stale 📊 appeared next to new answers | Step 3, measured in a toy first | `merge_or_reset` reducer + `"results": None` each turn |
| 7 | With memory, the model **re-used old tool data** instead of measuring | Step 3, turn 2 | `measured_at` + a freshness note **by code** (ℹ️ < 60 s, ⚠️ older) |
| 8 | After 14 messages of history the LLM **overruled the code's verdict** ("75% disk is a concern") | Step 4, turn 3 | `needs_attention()`: code writes the verdict; the LLM only explains flagged items |
| 9 | An LLM call was wasted on all-ok results that we then discarded | Step 4b | `all_ok` node + `after_tools` router skip the LLM |
| 10 | Code before `interrupt()` **runs twice** (resume re-runs the node from the top) | Experiment 4: printed twice | Only read-only work before `interrupt()`; side effects live in the `tools` node |
| 11 | An invalid request still asked for approval ("approval fatigue"), and an error looked like "🧹 Done" | Step 5, "0 days" | Code rejects invalid requests without asking; ❌ Failed vs 🧹 Done |

**What worked as designed:** a bare chat message "yes" made the model *request* the cleanup again, but only a `yes` at the ✋ prompt approved it, because the chat and approval channels are separate. The preview is computed from the model's **actual** arguments (it once chose `older_than_days=1`), so the human always sees what will really happen.

## ✅ Self-check answers

1. **Map the module 01 loop to the graph.**
   `llm.invoke(messages)` → `llm` node. `for call in tool_calls` → `tools` node. `if not response.tool_calls: return` → the `should_continue` router. Going back to the top of the loop → the edge `tools → llm`. `MAX_ITERATIONS` → `recursion_limit`. The `messages` list → `MessagesState`.
2. **What does the checkpointer store?**
   The **entire state** after every step, per `thread_id`: messages, `results`, `last_measured_at`, `approved`, and which node runs next. That's why custom fields persist across turns (failure 6) and why `interrupt()` can pause and resume.
3. **Why does `interrupt()` need a checkpointer?**
   Pausing means saving the state and exiting `invoke()`. Resuming loads that saved state, so without a checkpointer there's nothing to resume from.
4. **Why is the approval preview built in code and not by the LLM?**
   The human must approve what will *actually* run. The code computes it from the real arguments with the same `_old_files()` the tool uses; an LLM summary could be wrong or incomplete.

## ⚠️ Known limitations

- `InMemorySaver` loses all threads on exit. A SQLite or Postgres checkpointer (e.g. the local PG 18) would persist them.
- The freshness note also appears under out-of-scope refusals (honest but noisy).
- The LLM's wording can still be inaccurate (it said "denied" for a code rejection); the code lines (❌ / 🚫 / 🧹) are authoritative.
- The `all_ok` shortcut ends the turn after one tool round; an agent that works step by step would need a different design.

## ❓ Open questions

- Persist threads in Postgres and resume an approval after a restart?
- Approve via a web UI (FastAPI/Streamlit) instead of `input()`: the same `Command(resume=…)` mechanism.
- Use LangGraph's prebuilt `ToolNode` / `tools_condition` and compare them with my hand-written nodes.
