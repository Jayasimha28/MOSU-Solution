from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama
from tools import ALL_TOOLS

llm = ChatOllama(model="qwen2.5:3b", temperature=0)
llm_with_tools = llm.bind_tools(ALL_TOOLS)        # attach the 3 schemas to every request

messages = [
    SystemMessage(content="You are a Linux system monitoring assistant. Use tools to get real data. Never guess numbers."),
    HumanMessage(content="How full is my /home partition?"),
]

response = llm_with_tools.invoke(messages)

print("content   :", repr(response.content))
print("tool_calls:", response.tool_calls)