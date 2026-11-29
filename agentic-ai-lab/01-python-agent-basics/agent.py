"""Local laptop health agent: LLM decides which tools to call; code runs them,
judges thresholds and prints the numbers; the LLM writes the analysis."""

import json
import sys

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_ollama import ChatOllama
from tools import ALL_TOOLS

MAX_ITERATIONS = 5
TOOLS_BY_NAME = {t.name: t for t in ALL_TOOLS}  # "get_cpu_usage" -> tool object
OUT_OF_SCOPE_REPLY = "I can only help with this laptop's CPU, memory and disk health."

SYSTEM_PROMPT = f"""You are a Linux laptop health assistant for THIS machine only.
Scope: CPU, memory (RAM and swap) and disk. If the question is about anything else,
reply exactly "{OUT_OF_SCOPE_REPLY}" and call no tools.

Use the tools to get real data. Never guess numbers.
Each tool result contains a "status" (ok, warning or critical) and a "reason".
These statuses are final: do not re-judge the numbers or invent your own thresholds.

The numbers are shown to the user separately, so do NOT repeat them. Write only:
Needs attention: <each warning/critical area with its reason and one practical fix>,
or "Needs attention: nothing, all checked areas are ok."
If you could not get data for an area the user asked about, say it was not checked."""

llm = ChatOllama(model="qwen2.5:3b", temperature=0).bind_tools(ALL_TOOLS)


def execute_tool_call(call: dict, tools_by_name: dict | None = None) -> dict:
    """Run one tool call safely. Problems become error results the LLM can see.
    tools_by_name lets other modules reuse this with their own tool set."""
    tools_by_name = tools_by_name or TOOLS_BY_NAME
    tool = tools_by_name.get(call["name"])
    if tool is None:  # failure mode 7: model asked for a tool that doesn't exist
        return {"error": f"unknown tool '{call['name']}'. Available: {sorted(tools_by_name)}"}

    allowed = set(tool.args)  # argument names from the tool's schema
    invented = set(call["args"]) - allowed
    if invented:  # failure mode 6: model made up arguments
        print(f"            ⚠️  dropping invented args {sorted(invented)}")
    args = {k: v for k, v in call["args"].items() if k in allowed}

    try:
        return tool.invoke(args)
    except Exception as exc:  # noqa: BLE001 (deliberate: a tool crash must not kill the agent)
        return {"error": f"{type(exc).__name__}: {exc}"}


def format_facts(results: dict[str, dict]) -> str:
    """Code, not the LLM, prints the numbers (failure mode 3: copy mistakes)."""
    icons = {"ok": "✅", "warning": "⚠️ ", "critical": "🔴"}
    lines = []
    for name, r in results.items():
        if "error" in r:
            lines.append(f"❌ {name}: {r['error']}")
            continue
        facts = {k: v for k, v in r.items() if k not in ("status", "reason")}
        lines.append(f"{icons.get(r['status'], '?')} {name}: {facts}")
    return "\n".join(lines)


def run_agent(question: str) -> str:
    messages = [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=question)]
    results: dict[str, dict] = {}  # latest result per tool, for the facts section

    for i in range(1, MAX_ITERATIONS + 1):
        response = llm.invoke(messages)  # 1. ask the LLM
        messages.append(response)  #    keep its reply in history

        if not response.tool_calls:  # 2. no requests → final answer
            answer = response.content.strip()
            if not answer:  # failure mode 5: silent empty answer
                return "Error: the model returned an empty answer (no text, no tool calls)."
            if not results:  # nothing was measured (e.g. out-of-scope question)
                return answer
            return f"📊 Measured by code:\n{format_facts(results)}\n\n🧠 Analysis by LLM:\n{answer}"

        for call in response.tool_calls:  # 3. execute EVERY request
            print(f"  [iter {i}] → {call['name']}({call['args']})")
            result = execute_tool_call(call)
            print(f"            ← {result}")
            results[call["name"]] = result
            messages.append(ToolMessage(content=json.dumps(result), tool_call_id=call["id"]))

    return f"Stopped: reached MAX_ITERATIONS ({MAX_ITERATIONS}) without a final answer."


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Check my laptop health and tell me if anything needs attention."
    print("\n" + run_agent(question))
