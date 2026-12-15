# import asyncio
# import sys
# from pathlib import Path

# # 设置项目根路径
# PROJECT_ROOT = Path(__file__).resolve().parents[1]
# sys.path.insert(0, str(PROJECT_ROOT))

# from langchain_milvus import BM25BuiltInFunction, Milvus
# from langchain_ollama import OllamaEmbeddings

# from src.plant_agent.core.config import settings
# from src.plant_agent.core.logging import get_logger
# from src.plant_agent.infra.database import close_database
# from src.plant_agent.rag.pipeline import PDFRAGPipeline 

# logger = get_logger(__name__)


# def create_vector_store() -> Milvus:
#     """1. 初始化 Milvus 向量库（PDF 集合）"""
#     embeddings = OllamaEmbeddings(
#         model="qwen3-embedding:0.6b",
#         dimensions=1024,
#     )
#     return Milvus(
#         embedding_function=embeddings,
#         collection_name="plant_docs_knowledge", 
#         builtin_function=BM25BuiltInFunction(analyzer_params={"type": "chinese"}),
#         vector_field=["dense", "sparse"],
#         connection_args={"uri": settings.rag.milvus_url},
#         auto_id=True,
#     )


# def get_pdf_files() -> list[str]:
#     """2. 获取需要处理的 PDF 文件名列表（可改为自动扫描 docs 目录）"""
#     return [
#         "家庭园艺草本花卉栽培养护技术规程.pdf",
#         "楼内绿植、花卉养护、配置、 管理规范.pdf",
#         "室内常见家养绿植维护管理细则.pdf",
#         "室内绿植花卉养护指导手册.pdf",
#     ]


# async def main() -> None:
#     logger.info("正在初始化 PDF 解析管线...")
#     vector_store = create_vector_store()
#     pipeline = PDFRAGPipeline(vector_store)

#     try:
#         pdf_files = get_pdf_files()
#         logger.info("开始构建RAG知识库", file_count=len(pdf_files))

#         for index, pdf_name in enumerate(pdf_files, start=1):
#             logger.info(
#                 "开始处理 PDF 文档",
#                 progress=f"{index}/{len(pdf_files)}",
#                 file_name=pdf_name,
#             )
#             # 调用 Pipeline 进行解析、切分、入库
#             await pipeline.ingest(pdf_name)

#         logger.info("✅ 所有 PDF 文档 RAG 知识库构建完成！")

#     except Exception as e:
#         logger.error(f"处理 PDF 时发生错误: {e}", exc_info=True)
#     finally:
#         # 释放资源
#         pipeline.close()
#         vector_store.client.close()
#         await close_database()


# if __name__ == "__main__":
#     asyncio.run(main())
import asyncio
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.plant_agent.core.logging import get_logger
from src.plant_agent.infra.database import close_database
from src.plant_agent.infra.vector_store import get_vector_store, VectorStoreManager
from src.plant_agent.rag.pipeline import PDFRAGPipeline 

logger = get_logger(__name__)

async def main() -> None:
    logger.info("正在初始化 PDF 解析管线...")
    # 1. 获取全局 Milvus 实例
    vector_store = get_vector_store()
    # 2. 传入 Pipeline
    pipeline = PDFRAGPipeline(vector_store)
    
    pdf_files = [
        "家庭园艺草本花卉栽培养护技术规程.pdf",
        "楼内绿植、花卉养护、配置、 管理规范.pdf",
        "室内常见家养绿植维护管理细则.pdf",
        "室内绿植花卉养护指导手册.pdf",
    ]

    try:
        logger.info("开始构建RAG知识库", file_count=len(pdf_files))
        for index, pdf_name in enumerate(pdf_files, start=1):
            logger.info(f"进度: {index}/{len(pdf_files)}", file_name=pdf_name)
            await pipeline.ingest(pdf_name)

        logger.info("✅ 所有 PDF 文档 RAG 知识库构建完成！")

    except Exception as e:
        logger.error(f"处理 PDF 时发生错误: {e}", exc_info=True)
    finally:
        # 释放资源
        pipeline.close()
        VectorStoreManager.close() # 关闭全局 Milvus
        await close_database()

if __name__ == "__main__":
    asyncio.run(main())