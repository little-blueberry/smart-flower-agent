import asyncio
import sys
from pathlib import Path

# 设置项目根路径
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from langchain_core.documents import Document
from sqlalchemy import select

from src.plant_agent.core.logging import get_logger
from src.plant_agent.infra.database import close_database, AsyncSessionFactory
from src.plant_agent.modules.plant.models import Plant
# 🚨 导入全局向量库管理器
from src.plant_agent.infra.vector_store import get_structured_vector_store, VectorStoreManager

logger = get_logger(__name__)

async def find_all_plants() -> list[Plant]:
    """从 MySQL 读取所有已发布的植物"""
    async with AsyncSessionFactory() as session:
        result = await session.execute(select(Plant).where(Plant.status == 1))
        return list(result.scalars().all())

def build_plant_chunks(plant: Plant) -> list[Document]:
    """将结构化数据拼装成适合 RAG 的文本块 (这部分你的代码写得很好，原样保留)"""
    documents = []
    # 切片1：概述 (general)
    general_text = f"《{plant.name}》概述：{plant.summary or ''}\n{plant.description or ''}".strip()
    if len(general_text) > 10:
        documents.append(Document(
            page_content=general_text,
            metadata={"plant_id": plant.id, "plant_name": plant.name, "chunk_type": "general"}
        ))

    # 切片2：养护知识 (care)
    care_parts = []
    if plant.light_requirement: care_parts.append(f"光照：{plant.light_requirement}")
    if plant.water_requirement: care_parts.append(f"水分：{plant.water_requirement}")
    if plant.temperature_range: care_parts.append(f"温度：{plant.temperature_range}")
    if plant.humidity: care_parts.append(f"湿度：{plant.humidity}")
    if plant.soil: care_parts.append(f"土壤：{plant.soil}")
    
    if care_parts:
        care_text = f"《{plant.name}》养护指南：\n" + "；".join(care_parts) + "。"
        documents.append(Document(
            page_content=care_text,
            metadata={"plant_id": plant.id, "plant_name": plant.name, "chunk_type": "care"}
        ))

    # 切片3：安全提示 (safety)
    if plant.toxicity and "无毒" not in plant.toxicity:
        safety_text = f"《{plant.name}》安全提示：{plant.toxicity}。"
        documents.append(Document(
            page_content=safety_text,
            metadata={"plant_id": plant.id, "plant_name": plant.name, "chunk_type": "safety"}
        ))
    return documents

async def main() -> None:
    logger.info("正在连接 Milvus (结构化集合)...")
    # 🚨 直接获取结构化专用的 vector_store
    vector_store = get_structured_vector_store()

    try:
        plants = await find_all_plants()
        logger.info("开始构建结构化知识库", plant_count=len(plants))

        if not plants:
            logger.warning("没有找到植物数据，请检查 MySQL 数据库！")
            return

        all_documents = []
        for plant in plants:
            chunks = build_plant_chunks(plant)
            all_documents.extend(chunks)
            logger.info(f"已处理植物：{plant.name}", chunk_count=len(chunks))

        if not all_documents:
            logger.warning("没有生成有效切片。")
            return

        logger.info("正在检查并清理旧的集合...")
        if vector_store.client.has_collection("plant_structured"):
            vector_store.client.drop_collection("plant_structured")
            logger.info("旧集合已删除")

        logger.info(f"正在写入 {len(all_documents)} 个切片到 Milvus...")
        vector_store.add_documents(all_documents)
        logger.info("✅ 结构化知识库构建完成！")

    except Exception as e:
        logger.error(f"构建失败: {e}", exc_info=True)
    finally:
        # 🚨 注意：脚本结束时，关闭全局所有 Milvus 连接
        VectorStoreManager.close()
        await close_database()

if __name__ == "__main__":
    asyncio.run(main())