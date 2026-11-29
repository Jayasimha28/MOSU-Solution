import json
import sys
import uuid  # NEW
from pathlib import Path
from typing import Annotated

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_ollama import ChatOllama
from langgraph.checkpoint.memory import InMemorySaver  # NEW
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "01-python-agent-basics"))
from agent import SYSTEM_PROMPT, execute_tool_call, format_facts
from tools import ALL_TOOLS

llm = ChatOllama(model="qwen2.5:3b", temperature=0).bind_tools(ALL_TOOLS)


def merge_or_reset(old: dict | None, new: dict | None) -> dict:
    """Reducer: None means 'start fresh', a dict means 'merge in'."""
    if new is None:
        return {}
    return {**(old or {}), **new}


class HealthState(MessagesState):
    results: Annotated[dict, merge_or_reset]  # Part B: reset-able, so 📊 is never stale


def call_llm(state: HealthState) -> dict:
    # NEW: the system prompt is added on every call but NOT stored in the state,
    # so it doesn't pile up in the saved history turn after turn
    return {"messages": [llm.invoke([SystemMessage(content=SYSTEM_PROMPT), *state["messages"]])]}


def run_tools(state: HealthState) -> dict:
    tool_messages, results = [], {}
    for call in state["messages"][-1].tool_calls:
        print(f"  → {call['name']}({call['args']})")
        result = execute_tool_call(call)
        results[call["name"]] = result
        tool_messages.append(ToolMessage(content=json.dumps(result), tool_call_id=call["id"]))
    return {"messages": tool_messages, "results": results}


def should_continue(state: HealthState) -> str:
    return "tools" if state["messages"][-1].tool_calls else END


graph = StateGraph(HealthState)
graph.add_node("llm", call_llm)
graph.add_node("tools", run_tools)
graph.add_edge(START, "llm")
graph.add_conditional_edges("llm", should_continue, ["tools", END])
graph.add_edge("tools", "llm")
app = graph.compile(checkpointer=InMemorySaver())          # NEW: memory


def ask(question: str, thread_id: str) -> str:              # NEW: thread_id
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 10}
    try:
        # only the new message is sent; "results": None resets last turn's measurements
        final = app.invoke({"messages": [HumanMessage(content=question)], "results": None}, config)
    except GraphRecursionError:
        return "Stopped: step limit reached without a final answer."

    answer = final["messages"][-1].content.strip()
    if not answer:
        return "Error: the model returned an empty answer."
    results = final.get("results", {})
    if not results:
        return answer
    return f"📊 Measured by code:\n{format_facts(results)}\n\n🧠 Analysis by LLM:\n{answer}"


if __name__ == "__main__":                                  # NEW: chat loop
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