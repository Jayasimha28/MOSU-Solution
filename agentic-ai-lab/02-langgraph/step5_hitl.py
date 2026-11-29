"""Step 5: human-in-the-loop. The agent gets its first tool that CHANGES something
(deleting old files). The graph pauses with interrupt() and only continues after a
human types 'yes'. The tool can only touch a sandbox folder inside the lab."""

import json
import os
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Annotated

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_ollama import ChatOllama
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.types import Command, interrupt

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "01-python-agent-basics"))
from agent import execute_tool_call, format_facts
from step4_freshness import (
    ALL_OK_REPLY,
    freshness_note,
    merge_or_reset,
    needs_attention,
)
from tools import ALL_TOOLS as HEALTH_TOOLS

# --- Sandbox: the ONLY place the cleanup tools can touch (fixed in code, not an argument)
SANDBOX = Path(__file__).resolve().parents[1] / "experiments" / "scratch" / "hitl-sandbox"
DAY = 86400


def _old_files(older_than_days: int) -> list[Path]:
    if not 1 <= older_than_days <= 365:
        raise ValueError("older_than_days must be between 1 and 365")
    cutoff = time.time() - older_than_days * DAY
    return sorted(
        p for p in SANDBOX.glob("*") if p.is_file() and not p.is_symlink() and p.stat().st_mtime < cutoff
    )


def _describe(files: list[Path]) -> dict:
    return {
        "files": [p.name for p in files],
        "count": len(files),
        "total_kb": round(sum(p.stat().st_size for p in files) / 1024, 1),
    }


@tool
def preview_cache_cleanup(older_than_days: int = 7) -> dict:
    """Read-only: list files in the lab's cache sandbox older than N days (default 7) and their total size. Changes nothing."""
    return {"sandbox": SANDBOX.name, "older_than_days": older_than_days, **_describe(_old_files(older_than_days))}


@tool
def clean_cache(older_than_days: int = 7) -> dict:
    """DELETE files in the lab's cache sandbox older than N days (default 7). A human must approve first."""
    files = _old_files(older_than_days)
    summary = _describe(files)
    for p in files:
        p.unlink()
    return {"sandbox": SANDBOX.name, "deleted": summary["files"], "count": summary["count"], "freed_kb": summary["total_kb"]}


CLEANUP_TOOLS = [preview_cache_cleanup, clean_cache]
ALL_TOOLS = HEALTH_TOOLS + CLEANUP_TOOLS
TOOLS_BY_NAME = {t.name: t for t in ALL_TOOLS}
HEALTH_NAMES = {t.name for t in HEALTH_TOOLS}
NEEDS_APPROVAL = {"clean_cache"}  # tools that change something


def make_sandbox() -> None:
    """Ensure the dummy files exist: 4 'old' (30 days) and 2 'new' (today).
    Recreates any that a previous cleanup deleted, so the lab is repeatable."""
    SANDBOX.mkdir(parents=True, exist_ok=True)
    for i in range(1, 5):
        p = SANDBOX / f"old-cache-{i}.bin"
        if not p.exists():
            p.write_bytes(b"x" * 20_000)
            os.utime(p, (time.time() - 30 * DAY,) * 2)
    for i in range(1, 3):
        p = SANDBOX / f"new-cache-{i}.bin"
        if not p.exists():
            p.write_bytes(b"x" * 20_000)


# --- LLM ---------------------------------------------------------------------------
OUT_OF_SCOPE_REPLY = "I can only help with this laptop's health and the lab cache sandbox."
SYSTEM_PROMPT = f"""You are a Linux laptop assistant for THIS machine only. You can:
1. check CPU, memory and disk health (get_cpu_usage, get_memory_usage, get_disk_usage)
2. preview or clean old files in the lab's cache sandbox (preview_cache_cleanup, clean_cache)
For anything else, reply exactly "{OUT_OF_SCOPE_REPLY}" and call no tools.

Use tools to get real data. Never guess numbers. Health results carry a final "status": do not re-judge it.
clean_cache deletes files and a human must approve it. If a result says it was denied,
accept that, tell the user nothing was deleted, and do not call it again. Keep answers short."""

llm = ChatOllama(model="qwen2.5:3b", temperature=0).bind_tools(ALL_TOOLS)


class AgentState(MessagesState):
    results: Annotated[dict, merge_or_reset]  # this turn's tool results (reset every turn)
    last_measured_at: str | None  # newest health measurement in the thread
    approved: bool | None  # NEW: the human's decision this turn (reset every turn)
    rejected: str | None  # 5b: code rejected an invalid request before asking (reset every turn)


# --- Nodes -------------------------------------------------------------------------
def call_llm(state: AgentState) -> dict:
    return {"messages": [llm.invoke([SystemMessage(content=SYSTEM_PROMPT), *state["messages"]])]}


def approve(state: AgentState) -> dict:
    """NEW: pause the graph and ask a human. Everything BEFORE interrupt() re-runs on
    resume, so this part must stay read-only (building a preview is fine)."""
    calls = state["messages"][-1].tool_calls
    preview, invalid = [], []
    for call in calls:
        if call["name"] in NEEDS_APPROVAL:
            days = call["args"].get("older_than_days", 7)
            try:
                d = _describe(_old_files(days))
                preview.append(f"{call['name']}(older_than_days={days}) → would delete {d['count']} files, {d['total_kb']} KB: {d['files']}")
            except ValueError as exc:
                invalid.append(f"{call['name']}({call['args']}): {exc}")

    if invalid and not preview:
        # 5b: nothing valid to approve → don't bother the human (avoids approval fatigue).
        # Answer every tool call so the history stays well-formed.
        reason = "; ".join(invalid)
        rejected = [
            ToolMessage(content=json.dumps({"error": f"rejected by code, not executed: {reason}"}), tool_call_id=c["id"])
            for c in calls
        ]
        return {"approved": False, "rejected": reason, "messages": rejected}

    preview += [f"{line} → invalid, will fail" for line in invalid]  # mixed case: show it honestly
    decision = interrupt({"action": "delete files in the lab cache sandbox", "preview": preview})

    if decision in ("yes", "y"):
        return {"approved": True}
    # Denied: every tool call must still get a ToolMessage answer, or the history is malformed
    denied = [
        ToolMessage(content=json.dumps({"error": "denied by the human: nothing was executed"}), tool_call_id=c["id"])
        for c in calls
    ]
    return {"approved": False, "messages": denied}


def run_tools(state: AgentState) -> dict:
    now = datetime.now()
    tool_messages, results = [], {}
    for call in state["messages"][-1].tool_calls:
        print(f"  → {call['name']}({call['args']})")
        result = execute_tool_call(call, TOOLS_BY_NAME)
        if call["name"] in HEALTH_NAMES:
            result = {**result, "measured_at": now.strftime("%H:%M:%S")}
        results[call["name"]] = result
        tool_messages.append(ToolMessage(content=json.dumps(result), tool_call_id=call["id"]))
    update = {"messages": tool_messages, "results": results}
    if HEALTH_NAMES & results.keys():
        update["last_measured_at"] = now.isoformat(timespec="seconds")
    return update


def all_ok(state: AgentState) -> dict:
    return {"messages": [AIMessage(content=ALL_OK_REPLY)]}


# --- Routers -----------------------------------------------------------------------
def should_continue(state: AgentState) -> str:
    calls = state["messages"][-1].tool_calls
    if not calls:
        return END
    return "approve" if any(c["name"] in NEEDS_APPROVAL for c in calls) else "tools"  # NEW


def after_approve(state: AgentState) -> str:  # NEW
    return "tools" if state["approved"] else "llm"


def after_tools(state: AgentState) -> str:
    results = state["results"]
    only_health = results.keys() <= HEALTH_NAMES
    return "all_ok" if only_health and not needs_attention(results) else "llm"


graph = StateGraph(AgentState)
graph.add_node("llm", call_llm)
graph.add_node("approve", approve)
graph.add_node("tools", run_tools)
graph.add_node("all_ok", all_ok)
graph.add_edge(START, "llm")
graph.add_conditional_edges("llm", should_continue, ["approve", "tools", END])
graph.add_conditional_edges("approve", after_approve, ["tools", "llm"])
graph.add_conditional_edges("tools", after_tools, ["llm", "all_ok"])
graph.add_edge("all_ok", END)
app = graph.compile(checkpointer=InMemorySaver())  # interrupt() REQUIRES a checkpointer


# --- Driver ------------------------------------------------------------------------
def ask(question: str, thread_id: str) -> str:
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 12}
    turn_input = {"messages": [HumanMessage(content=question)], "results": None, "approved": None, "rejected": None}
    try:
        final = app.invoke(turn_input, config)
        while "__interrupt__" in final:  # NEW: the graph paused and is waiting for a human
            request = final["__interrupt__"][0].value
            print(f"\n✋ APPROVAL NEEDED: {request['action']}")
            for line in request["preview"]:
                print(f"   {line}")
            decision = input("   Type 'yes' to approve, anything else to deny: ").strip().lower()
            final = app.invoke(Command(resume=decision), config)  # resume where it paused
    except GraphRecursionError:
        return "Stopped: step limit reached without a final answer."

    answer = final["messages"][-1].content.strip()
    results = final.get("results", {})
    health = {n: r for n, r in results.items() if n in HEALTH_NAMES}
    actions = {n: r for n, r in results.items() if n not in HEALTH_NAMES}

    parts = []
    if health:
        parts.append(f"📊 Measured by code:\n{format_facts(health)}")
        flagged = needs_attention(health)
        if flagged:
            parts.append("⚠️  Needs attention (decided by code):\n" + "\n".join(f"- {f}" for f in flagged))
    done = {n: r for n, r in actions.items() if "error" not in r}
    failed = {n: r for n, r in actions.items() if "error" in r}
    if done:
        parts.append("🧹 Done by code:\n" + "\n".join(f"- {n}: {r}" for n, r in done.items()))
    if failed:  # 5b: an error must never look like success
        parts.append("❌ Failed (nothing changed):\n" + "\n".join(f"- {n}: {r['error']}" for n, r in failed.items()))
    if final.get("rejected"):
        parts.append(f"❌ Rejected by code before asking you (invalid request): {final['rejected']}")
    elif final.get("approved") is False:
        parts.append("🚫 Denied by you: nothing was deleted.")
    parts.append(f"{'✅' if answer == ALL_OK_REPLY else '🧠'} {answer or 'Error: empty answer.'}")
    if not results and final.get("approved") is None and final.get("last_measured_at"):
        parts.append(freshness_note(final["last_measured_at"]))
    return "\n\n".join(parts)


if __name__ == "__main__":
    make_sandbox()
    print(f"sandbox: {SANDBOX}  ({len(list(SANDBOX.iterdir()))} files)")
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
