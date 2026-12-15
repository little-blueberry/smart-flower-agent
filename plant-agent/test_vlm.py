import asyncio
import base64
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage
from src.plant_agent.core.config import settings

async def main():
    # 1. 初始化视觉模型
    vlm = ChatOpenAI(
        model=settings.llm.vlm_model, # 注意这里要用带 vl 的模型，如 qwen-vl-max
        api_key=settings.llm.api_key,
        base_url=settings.llm.base_url,
        max_tokens=512,
    )

    # 2. 准备提示词和图片
    text_prompt = "请识别图片中的植物，并用 JSON 输出：{'plant_name': '植物名', 'features': ['特征1', '特征2']}。不要输出多余的解释。"
    
    # 👇 这里用一张网上的绿萝图片做测试
    image_url = "https://pic.rmb.bdstatic.com/bjh/bb81564a6f9/241116/9617d881d6d3aecfd6eb40a535b4ed42.jpeg"

    # 3. 组装多模态消息
    message = HumanMessage(
        content=[
            {"type": "text", "text": text_prompt},
            {"type": "image_url", "image_url": {"url": image_url}},
        ]
    )

    print("正在请求视觉大模型...")
    response = await vlm.ainvoke([message])
    
    print("\n--- VLM 识别结果 ---")
    print(response.content)

if __name__ == "__main__":
    asyncio.run(main())