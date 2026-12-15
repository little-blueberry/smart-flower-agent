import sys
from pathlib import Path

# 把项目根目录（plant-agent）加入 Python 搜索路径
ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

# 下面再写你的导入
from src.plant_agent.agent.graph import init_plant_graph
# ...



import asyncio
import base64
from langchain_core.messages import HumanMessage
from src.plant_agent.agent.graph import init_plant_graph
from src.plant_agent.infra.vector_store import get_pdf_vector_store, get_structured_vector_store, VectorStoreManager
from src.plant_agent.infra.checkpointer import init_checkpointer, close_checkpointer

async def run_test(graph, name: str, message: str, thread_id: str, images: list[str] = None):
    print(f"\n{'='*50}\n🧪 场景: {name}\n💬 文本: {message}")
    config = {"configurable": {"thread_id": thread_id}}
    initial_state = {
        "messages": [HumanMessage(content=message)],
        "input_images": images or [],  # 👈 传图片
        "user_id": 1,
        "session_id": 1,
    }
    try:
        result = await graph.ainvoke(initial_state, config=config)
        ans = result.get("answer") or (result["messages"][-1].content if result.get("messages") else "")
        print(f"✅ 回答:\n{ans}")
    except Exception as e:
        print(f"❌ 失败: {e}")

async def main():
    pdf_vs = get_pdf_vector_store()
    structured_vs = get_structured_vector_store()
    checkpointer = await init_checkpointer()
    graph = init_plant_graph(checkpointer, pdf_vs, structured_vs)

    # 准备一张测试图片（换成你本地真实图片路径）
    img_path = "https://pic.rmb.bdstatic.com/bjh/bb81564a6f9/241116/9617d881d6d3aecfd6eb40a535b4ed42.jpeg"  # 请确保有此文件，或改成真实路径
    

    try:
        # 1. RAG 纯文本问答
        await run_test(graph, "RAG养护问答", "绿萝的浇水频率是多久？", "test_qa_001")

        # 2. 视觉识别（带图，直接传URL）
        await run_test(
            graph,
            "多模态视觉识别",
            "帮我看看这是什么植物，叶子有点黄",
            "test_vision_001",
            images=[img_path]
        )

        # 3. 推荐、闲聊、寒暄...
        await run_test(graph, "推荐", "卧室朝北，推荐植物", "test_rec_001")
        await run_test(graph, "闲聊1", "今天天气不错", "test_chat_001")
        await run_test(graph, "闲聊2", "我挺无聊的", "test_chat_001")
        await run_test(graph, "闲聊3", "你真好玩", "test_chat_001")
        await run_test(graph, "闲聊4(超限)", "再聊会儿", "test_chat_001")
        await run_test(graph, "寒暄", "谢谢", "test_social_001")
    finally:
        await close_checkpointer()
        VectorStoreManager.close()

if __name__ == "__main__":
    asyncio.run(main())