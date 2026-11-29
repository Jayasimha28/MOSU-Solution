from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama

llm = ChatOllama(model="qwen2.5:3b", temperature=0)
system = SystemMessage(content="You are a concise Linux assistant. Max 2 sentences.")

q1 = "What is swap memory?"
q2 = "How do I check it on my machine?"

r1 = llm.invoke([system, HumanMessage(content=q1)])
print("Q1:", q1, "\nA1:", r1.content, "\n")

r2 = llm.invoke([system, HumanMessage(content=q2)])   # no history sent!
print("Q2:", q2, "\nA2:", r2.content)