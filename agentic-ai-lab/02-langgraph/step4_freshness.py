"""Step 4: data freshness. Every measurement is timestamped, and when a turn
answers from memory (no new tool calls), CODE tells the user how old the data is."""

import json
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Annotated

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_ollama import ChatOllama
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "01-python-agent-basics"))
from agent import SYSTEM_PROMPT, execute_tool_call, format_facts
from tools import ALL_TOOLS

llm = ChatOllama(model="qwen2.5:3b", temperature=0).bind_tools(ALL_TOOLS)

STALE_AFTER_SECONDS = 60  # older than this → ⚠️ instead of ℹ️


def merge_or_reset(old: dict | None, new: dict | None) -> dict:
    """Reducer: None means 'start fresh', a dict means 'merge in'."""
    if new is None:
        return {}
    return {**(old or {}), **new}


class HealthState(MessagesState):
    results: Annotated[dict, merge_or_reset]  # THIS turn's measurements (reset every turn)
    last_measured_at: str | None  # NEW: newest measurement in the thread (survives turns)


def call_llm(state: HealthState) -> dict:
    return {"messages": [llm.invoke([SystemMessage(content=SYSTEM_PROMPT), *state["messages"]])]}


def run_tools(state: HealthState) -> dict:
    now = datetime.now()
    stamp = now.strftime("%H:%M:%S")
    tool_messages, results = [], {}
    for call in state["messages"][-1].tool_calls:
        print(f"  → {call['name']}({call['args']})")
        result = {**execute_tool_call(call), "measured_at": stamp}  # NEW: timestamp every result
        results[call["name"]] = result
        tool_messages.append(ToolMessage(content=json.dumps(result), tool_call_id=call["id"]))
    return {
        "messages": tool_messages,
        "results": results,
        "last_measured_at": now.isoformat(timespec="seconds"),  # NEW
    }


def needs_attention(results: dict[str, dict]) -> list[str]:
    """Step 4b: CODE decides what needs attention, from the tools' status fields.
    The LLM can no longer overrule a verdict (it did after a long history)."""
    flagged = []
    for name, r in results.items():
        if "error" in r:
            flagged.append(f"{name}: not checked ({r['error']})")
        elif r.get("status") in ("warning", "critical"):
            flagged.append(f"{name}: {r['status']}: {r['reason']}")
    return flagged


ALL_OK_REPLY = "Needs attention: nothing, all checked areas are ok."


def all_ok(state: HealthState) -> dict:
    """Step 4c: everything is ok → code writes the reply; no second LLM call needed.
    It's stored as an AIMessage so the saved history stays well-formed."""
    return {"messages": [AIMessage(content=ALL_OK_REPLY)]}


def should_continue(state: HealthState) -> str:
    return "tools" if state["messages"][-1].tool_calls else END


def after_tools(state: HealthState) -> str:
    """Step 4c: only wake the LLM if there is something to explain."""
    return "llm" if needs_attention(state["results"]) else "all_ok"


graph = StateGraph(HealthState)
graph.add_node("llm", call_llm)
graph.add_node("tools", run_tools)
graph.add_node("all_ok", all_ok)  # NEW (4c)
graph.add_edge(START, "llm")
graph.add_conditional_edges("llm", should_continue, ["tools", END])
graph.add_conditional_edges("tools", after_tools, ["llm", "all_ok"])  # was: tools → llm
graph.add_edge("all_ok", END)
app = graph.compile(checkpointer=InMemorySaver())


def freshness_note(last_measured_at: str) -> str:
    """Code, not the LLM, tells the user how old the data behind an answer is."""
    measured = datetime.fromisoformat(last_measured_at)
    age = int((datetime.now() - measured).total_seconds())
    icon = "⚠️ " if age > STALE_AFTER_SECONDS else "ℹ️ "
    return (
        f"{icon} No new measurements this turn. This answer may rely on earlier data "
        f"from {measured:%H:%M:%S} ({age}s ago). Ask for a fresh check if it matters."
    )


def ask(question: str, thread_id: str) -> str:
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 10}
    try:
        final = app.invoke({"messages": [HumanMessage(content=question)], "results": None}, config)
    except GraphRecursionError:
        return "Stopped: step limit reached without a final answer."

    answer = final["messages"][-1].content.strip()
    if not answer:
        return "Error: the model returned an empty answer."

    results = final.get("results", {})
    if results:  # measured this turn → fresh numbers + verdict by code
        report = f"📊 Measured by code:\n{format_facts(results)}"
        flagged = needs_attention(results)
        if not flagged:  # all ok: the LLM's opinion isn't shown, so it can't contradict
            return f"{report}\n\n✅ {ALL_OK_REPLY}"
        items = "\n".join(f"- {f}" for f in flagged)
        return (
            f"{report}\n\n⚠️  Needs attention (decided by code):\n{items}"
            f"\n\n🧠 Explanation and suggested fixes by LLM:\n{answer}"
        )

    last = final.get("last_measured_at")
    if last:  # NEW: answered from memory → say how old the data is
        return f"{answer}\n\n{freshness_note(last)}"
    return answer  # nothing ever measured in this thread


if __name__ == "__main__":
    thread_id = uuid.uuid4().hex[:8]
    print(f"thread {thread_id}  ('new' = fresh thread, 'exit' = quit)")
    while True:
        q = input("\nYou: ").strip()
        if q.lower() in ("exit", "quit"):
            break
        if q.lower() == "new":
            thread_id = uuid.uuid4().hex[:8]
            print(f"started thread {thread_id}")
            continue
        if q:
            print(ask(q, thread_id))
            saved = app.get_state({"configurable": {"thread_id": thread_id}}).values
            print(f"   [thread {thread_id} | messages saved: {len(saved['messages'])}]")
