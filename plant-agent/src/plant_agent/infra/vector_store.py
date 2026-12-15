from langchain_milvus import Milvus, BM25BuiltInFunction
from langchain_ollama import OllamaEmbeddings
from src.plant_agent.core.config import settings
from src.plant_agent.core.logging import get_logger

logger = get_logger(__name__)

class VectorStoreManager:
    """全局向量库管理器（支持多集合缓存）"""
    _instances: dict[str, Milvus] = {}

    @classmethod
    def get_instance(cls, collection_name: str) -> Milvus:
        if collection_name not in cls._instances:
            logger.info(f"初始化 Milvus 连接，集合: {collection_name}")
            embeddings = OllamaEmbeddings(
                model="qwen3-embedding:0.6b",
                dimensions=1024,
            )
            cls._instances[collection_name] = Milvus(
                embedding_function=embeddings,
                collection_name=collection_name, 
                builtin_function=BM25BuiltInFunction(analyzer_params={"type": "chinese"}),
                vector_field=["dense", "sparse"],
                connection_args={"uri": settings.rag.milvus_url},
                auto_id=True,
            )
        return cls._instances[collection_name]

    @classmethod
    def close(cls):
        for name, store in cls._instances.items():
            if store.client:
                store.client.close()
                logger.info(f"Milvus 集合 [{name}] 连接已关闭")
        cls._instances.clear()

# 快捷获取方法
def get_pdf_vector_store() -> Milvus:
    return VectorStoreManager.get_instance("plant_docs_knowledge")

def get_structured_vector_store() -> Milvus:
    return VectorStoreManager.get_instance("plant_structured")