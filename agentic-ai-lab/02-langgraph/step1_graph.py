import json
import sys
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_ollama import ChatOllama
from langgraph.graph import END, START, MessagesState, StateGraph

# Reuse module 01: same tools, same safe execution, same prompt
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "01-python-agent-basics"))
from agent import SYSTEM_PROMPT, execute_tool_call
from tools import ALL_TOOLS

llm = ChatOllama(model="qwen2.5:3b", temperature=0).bind_tools(ALL_TOOLS)


# --- Nodes: take the state, return an UPDATE to it --------------------------
def call_llm(state: MessagesState) -> dict:
    response = llm.invoke(state["messages"])
    return {"messages": [response]}  # appended to the history, not replacing it


def run_tools(state: MessagesState) -> dict:
    last = state["messages"][-1]
    tool_messages = []
    for call in last.tool_calls:
        print(f"  → {call['name']}({call['args']})")
        result = execute_tool_call(call)
        tool_messages.append(ToolMessage(content=json.dumps(result), tool_call_id=call["id"]))
    return {"messages": tool_messages}


# --- Conditional edge: decide where to go next ------------------------------
def should_continue(state: MessagesState) -> str:
    return "tools" if state["messages"][-1].tool_calls else END


# --- Wire the graph -----------------------------------------------------------
graph = StateGraph(MessagesState)
graph.add_node("llm", call_llm)
graph.add_node("tools", run_tools)
graph.add_edge(START, "llm")
graph.add_conditional_edges("llm", should_continue, ["tools", END])
graph.add_edge("tools", "llm")
app = graph.compile()

if __name__ == "__main__":
    print(app.get_graph().draw_mermaid())
    question = " ".join(sys.argv[1:]) or "Check my laptop health and tell me if anything needs attention."
    final = app.invoke(
        {"messages": [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=question)]},
        {"recursion_limit": 10},
    )
    # for m in final["messages"]:
    #     print(m.type, "→", str(m.content)[:80])
        
    print("\n" + final["messages"][-1].content)