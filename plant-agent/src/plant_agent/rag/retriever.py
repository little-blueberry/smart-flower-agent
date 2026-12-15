from langchain_milvus import Milvus
from pymilvus import Function, FunctionType

from src.plant_agent.infra.database import AsyncSessionFactory
from src.plant_agent.rag.models import PlantParentChunk 
from src.plant_agent.rag.repository import ParentChunkRepository
from src.plant_agent.core.logging import get_logger

logger = get_logger(__name__)

def create_reranker(query: str) -> Function:
    """Milvus 的重排模型（调用阿里云 gte-rerank）"""
    return Function(
        name="dashscope_semantic_ranker",
        input_field_names=["text"],
        function_type=FunctionType.RERANK,
        params={
            "reranker": "model",
            "provider": "ali",
            "model_name": "gte-rerank-v2",
            "queries": [query],
            "max_client_batch_size": 5,
        },
    )

class PDFRetriever: 

    def __init__(self, vector_store: Milvus):
        self.vector_store = vector_store
        logger.info("PDF 检索器初始化完成✅️")

    # ⚠️ 注意：去掉了 product_id 参数
    async def retrieve(self, query: str, k: int = 3) -> list[PlantParentChunk]:
        # 1. 混合检索并重排（去掉了 expr=... 的过滤条件）
        child_chunks = await self.vector_store.asimilarity_search(
            query=query,
            k=k,
            fetch_k=10,
            reranker=create_reranker(query),
        )

        # 2. 提取 parent_id 并去重
        parent_ids = list(dict.fromkeys(
            child.metadata["parent_id"] for child in child_chunks
        ))
        if not parent_ids:
            return []

        # 3. 根据 parent_id 去 MySQL 批量查询父块
        async with AsyncSessionFactory() as session:
            repository = ParentChunkRepository(session)
            parent_chunks = await repository.list_by_ids(parent_ids)

        # 4. 按照子块召回的先后顺序，组装父文档
        parent_chunk_map = {str(parent.id): parent for parent in parent_chunks}
        return [
            parent_chunk_map[parent_id]
            for parent_id in parent_ids if parent_id in parent_chunk_map
        ]