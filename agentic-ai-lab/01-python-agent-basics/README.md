# 01 · Python Agent Basics: Local System Monitoring Agent

> Weekend 1, Sunday (2026-11-29) · `qwen2.5:3b` on Ollama · CPU only · ₹0

## 🎯 What I built

A local AI agent that answers *"Check my laptop health and tell me if anything needs attention."*
The LLM decides **which** tools to call. Python tools read CPU, RAM, swap and disk with `psutil` and judge them against fixed thresholds. Code prints the numbers, and the LLM writes a short analysis. Questions outside CPU, memory and disk are refused.

## ⚙️ How it works

```mermaid
sequenceDiagram
    actor User
    participant Agent as agent.py (loop)
    participant LLM as qwen2.5:3b
    participant Tools as tools.py
    User->>Agent: question
    Agent->>LLM: system prompt + question + 3 tool schemas
    LLM-->>Agent: tool_calls (e.g. cpu, memory, disk in parallel)
    Agent->>Tools: execute_tool_call(): validate name + args, run, catch errors
    Tools-->>Agent: facts + status (ok/warning/critical) + reason
    Agent->>LLM: ToolMessage per call (matched by tool_call_id)
    LLM-->>Agent: final text (no tool_calls)
    Agent-->>User: 📊 numbers printed by code + 🧠 analysis by LLM
```

1. Send messages plus tool schemas to the LLM.
2. If the reply has `tool_calls`, run **every** one and append a `ToolMessage` with the matching `tool_call_id`, then go back to step 1.
3. If there are no `tool_calls`, that's the final answer. An empty answer is treated as an error.
4. Stop after `MAX_ITERATIONS = 5`. A health check needs 2 LLM calls.

**Who does what:**

| Job | Done by | Why |
|---|---|---|
| Choose tools, extract arguments | LLM | Understanding language is what it's good at |
| Read the numbers | Code (`psutil`) | The LLM can't see the machine |
| Apply thresholds → `status` | Code (`assess_*`) | Deterministic and testable; the LLM gave three different verdicts for the same data |
| Print the numbers | Code (`format_facts`) | The LLM copied `1.47` where the value was `1.4` |
| Explain, prioritise, suggest fixes | LLM | Wording and judgement in plain English |

## 📁 Files

| File | Purpose |
|---|---|
| `step1_hello_llm.py` | One LLM call: messages in, `AIMessage` out |
| `step2a_no_memory.py` | Shows the model is stateless |
| `step2b_chat.py` | Chat loop with history |
| `step3_tool_call.py` | The model *requests* a tool; nothing runs yet |
| `tools.py` | 3 read-only tools + `assess_*` threshold functions |
| `agent.py` | The hardened agent loop |
| [`../tests/test_01_tools.py`](../tests/test_01_tools.py) | 22 pytest tests, no LLM needed |

```bash
cd agentic-ai-lab && source .venv/bin/activate
python 01-python-agent-basics/agent.py                                   # health check
python 01-python-agent-basics/agent.py "Is my swap usage a problem?"     # any question
pytest tests/ -v
```

## 🧠 Key concepts I can now explain

- **Messages and roles:** system / human / ai / tool. The **system message** is the main control lever: removing it gave 603 tokens of Windows/macOS advice instead of a 33-token Linux answer.
- **Stateless model:** "memory" is just my code re-sending the history, so input tokens grow every turn (30 → 76 → 125 over 3 turns with the 3B; 30 → 92 → 159 with the 7B, whose longer answers bloat the history faster).
- **Temperature 0** for agents: the same input should give the same decision.
- **Tool schema:** the function name, **docstring** and type hints become what the model sees. No docstring → `@tool` refuses to build the tool.
- **The model never executes anything:** `tool_calls` is just a request; my code decides whether to run it.
- **Parallel tool calls:** one reply can ask for several tools, so the loop must run them all.
- **Debugging question:** did the model *have* the right information? If not, it's a code problem; if so, it's a model limitation. Example: the 3B model answered "what did I ask first?" wrongly even though the full history was sent; the 7B got it right, but it's slower and uses more RAM (about 3 times slower by estimate, not yet measured).

## 🐛 What broke and how I fixed it (8 failure modes)

| # | Failure | How I found it | Fix |
|---|---|---|---|
| 1 | Ambiguous labels: `percent` read as **free**; load average order reversed | Step 4 runs | Self-describing keys: `used_percent`, `load_avg_1min/5min/15min` |
| 2 | False all-clear: "Nothing needs attention" with the CPU tool missing | Removed the tool from `ALL_TOOLS` | Prompt: say "not checked"; never claim fine without data |
| 3 | LLM copied a number wrong (`1.47` instead of `1.4`) | Comparing the tool output with the report | Code prints the numbers |
| 4 | Same health, three different verdicts (29% swap "almost full", 47% RAM "high") | Running it 3 times | Thresholds in code → `status` + `reason` |
| 5 | Silent empty answer when results weren't sent back | Experiment K | Empty answer → explicit error |
| 6 | Invented argument `get_memory_usage({'path': '/swap'})` | Experiment M | Drop args not in the schema, with a warning |
| 7 | Unknown tool name would crash with `KeyError` | Code review | Return an error result the LLM can see |
| 8 | Weather question → ran a health check anyway | Experiment N | Scope rule in the system prompt |

Also: `MAX_ITERATIONS = 1` (experiment L) **failed loudly**, which is the right way to fail, unlike K.

## ✅ Self-check answers

1. **Why do the `assess_*` functions take plain numbers instead of calling psutil?**
   So they're pure and testable: I can check "95% disk → critical" without filling my disk. It also separates *reading facts* (psutil) from *judging them* (rules).
2. **What if invented args weren't dropped and the tool accepted `path`?**
   The tool would run against `/swap`. That would either crash, or worse, return data for the wrong path that the LLM then reports confidently. Dropping unknown keys only protects against *extra* arguments; a tool that genuinely takes `path` still needs its *value* validated.
3. **Why return an error result instead of raising?**
   The agent keeps running and the other tools' results aren't lost. The LLM sees the error and can report "not checked" or retry, so the failure is **visible** rather than a crash or a silent gap.
4. **Prompt or code: which stopped the inconsistent verdicts?**
   The **code**. `assess_memory(11.5, 29.0)` always returns `ok`, proven by `test_assess_memory[11.5-29.0-ok]`. The prompt line "statuses are final" only stops the LLM re-judging them.

## ❓ Open questions

- The thresholds suit this laptop; would a server need different values? Should they live in a config file?
- Check every mounted filesystem, not just `/`?
- An overall status (the worst of the three) so a script or cron job could alert without the LLM at all?
- The refusal sentence gets paraphrased by the 3B model. Enforce exact wording in code?
- Next (module 02): rebuild this loop as a LangGraph graph and compare.
