import json
import operator  # NEW
import sys
from pathlib import Path
from typing import Annotated  # NEW

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_ollama import ChatOllama
from langgraph.errors import GraphRecursionError  # NEW
from langgraph.graph import END, START, MessagesState, StateGraph

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "01-python-agent-basics"))
from agent import SYSTEM_PROMPT, execute_tool_call, format_facts  # NEW: format_facts
from tools import ALL_TOOLS

llm = ChatOllama(model="qwen2.5:3b", temperature=0).bind_tools(ALL_TOOLS)


class HealthState(MessagesState):                  # NEW: extend the state
    results: Annotated[dict, operator.or_]         # reducer: merge, don't overwrite


def call_llm(state: HealthState) -> dict:
    return {"messages": [llm.invoke(state["messages"])]}


def run_tools(state: HealthState) -> dict:
    tool_messages, results = [], {}
    for call in state["messages"][-1].tool_calls:
        print(f"  → {call['name']}({call['args']})")
        result = execute_tool_call(call)
        results[call["name"]] = result             # NEW: keep the clean dict
        tool_messages.append(ToolMessage(content=json.dumps(result), tool_call_id=call["id"]))
    return {"messages": tool_messages, "results": results}   # NEW: update BOTH fields


def should_continue(state: HealthState) -> str:
    return "tools" if state["messages"][-1].tool_calls else END


graph = StateGraph(HealthState)                    # NEW: our state type
graph.add_node("llm", call_llm)
graph.add_node("tools", run_tools)
graph.add_edge(START, "llm")
graph.add_conditional_edges("llm", should_continue, ["tools", END])
graph.add_edge("tools", "llm")
app = graph.compile()


def ask(question: str) -> str:                     # NEW: the module 01 guards, around the graph
    try:
        final = app.invoke(
            {"messages": [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=question)]},
            {"recursion_limit": 10},
        )
    except GraphRecursionError:
        return "Stopped: step limit reached without a final answer."

    answer = final["messages"][-1].content.strip()
    if not answer:
        return "Error: the model returned an empty answer."
    results = final.get("results", {})
    if not results:                                # nothing measured (e.g. out of scope)
        return answer
    return f"📊 Measured by code:\n{format_facts(results)}\n\n🧠 Analysis by LLM:\n{answer}"


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Check my laptop health and tell me if anything needs attention."
    print("\n" + ask(question))