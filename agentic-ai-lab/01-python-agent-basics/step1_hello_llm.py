from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama

llm = ChatOllama(model="qwen2.5:3b", temperature=0)

messages = [
    SystemMessage(content="You are a concise Linux system assistant. Answer in 2 sentences max."),
    HumanMessage(content="What does high swap usage on a laptop usually mean?"),
]

response = llm.invoke(messages)

print(type(response).__name__)
print(response.content)
print(response.usage_metadata)