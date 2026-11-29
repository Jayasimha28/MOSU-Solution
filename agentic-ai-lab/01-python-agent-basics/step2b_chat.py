from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama

llm = ChatOllama(model="qwen2.5:3b", temperature=0)

history = [SystemMessage(content="You are a concise Linux assistant. Max 2 sentences.")]

while True:
    user_input = input("\nYou: ").strip()
    if user_input.lower() in ("exit", "quit"):
        break

    history.append(HumanMessage(content=user_input))
    response = llm.invoke(history)
    history.append(response)          # the AIMessage goes into history too

    print("AI:", response.content)
    print(f"   [messages: {len(history)} | input tokens: {response.usage_metadata['input_tokens']}]")