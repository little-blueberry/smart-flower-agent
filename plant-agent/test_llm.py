import asyncio
from langchain_openai import ChatOpenAI
from src.plant_agent.core.config import settings

async def main():
    # 1. 初始化模型 (OpenAI 兼容模式)
    llm = ChatOpenAI(
        model=settings.llm.chat_model,
        api_key=settings.llm.api_key,
        base_url=settings.llm.base_url,
        temperature=0.7,
    )

    print("正在请求大模型...")
    # 2. 发起异步调用
    response = await llm.ainvoke("你好，请用一句话介绍你自己。")
    
    # 3. 打印结果
    print("\n--- 模型回复 ---")
    print(response.content)

if __name__ == "__main__":
    asyncio.run(main())