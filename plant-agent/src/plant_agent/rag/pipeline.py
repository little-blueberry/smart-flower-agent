from pathlib import Path
from uuid import uuid4

from langchain_openai import ChatOpenAI 
from langchain_core.documents import Document
from langchain_milvus import Milvus
from langchain_text_splitters import (
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
)
from mineru import MinerU

from src.plant_agent.core.config import settings
from src.plant_agent.infra.database import AsyncSessionFactory
from src.plant_agent.rag.models import PlantParentChunk
from src.plant_agent.rag.repository import ParentChunkRepository
from src.plant_agent.core.logging import get_logger

logger = get_logger(__name__)

APP_ROOT = Path(__file__).resolve().parents[3] 

MARKDOWN_OPTIMIZATION_PROMPT = """
下面这份 Markdown 文档是从植物养护手册的 PDF 解析得来，解析时可能出现了排版错乱。
你是一个专业的园艺编辑，请帮我转为格式正确的 Markdown，特别是标题编号要正确。
- 标题等级要从 1 级标题开始，逐层增加。
- 输出结果中不要包含正文开始之前的部分。
- 输出结果只包含 Markdown 正文，不要解释或代码围栏。
- 不要修改植物的养护知识。
""".strip()

# 加载和解析文档 -- 切分文档 -- 存入向量库 -- 存入数据库
class PDFRAGPipeline:

    def __init__(self, vector_store: Milvus) -> None:
        self._vector_store = vector_store

        # 1.初始化文档解析工具
        self._mineru = MinerU(settings.rag.mineru_token)

        self._model = ChatOpenAI(
            model=settings.llm.chat_model,
            api_key=settings.llm.api_key,
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
            extra_body={"enable_thinking": False},
            max_tokens=100000,
        )

        # 2.初始化文档切分工具
        # 2.1 初始化Markdown切分工具 ，切父块
        self._markdown_splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=[
                ("#", "h1"),
                ("##", "h2"),
                ("###", "h3"),
                ("####", "h4"),
            ],
            strip_headers=True,
        )
        # 2.2 初始化递归切分器 ， 切子块
        self._child_splitter = RecursiveCharacterTextSplitter(
            chunk_size=500,
            chunk_overlap=50,
            separators=["\n\n", "\n", "。", "；", ";", "，", ","],
            keep_separator="end",
        )
        logger.info("PDF RAG Pipeline 初始化完成✅️")

    async def ingest(self, doc_name: str) -> None:
        # 1.解析并优化植物养护手册
        markdown = self._parse_and_optimize(doc_name)

        # 2.切分父块和子块
        parent_chunks, child_chunks = self._chunk(markdown, doc_name)

        # 3.子块存入Milvus
        self._save_child_chunks(doc_name, child_chunks)

        # 4.父块存入MySQL
        await self._save_parent_chunks(doc_name, parent_chunks)

    # 文档解析部分（抽取成一个函数）
    def _parse_and_optimize(self, doc_name: str) -> str:
        # 1.使用MinerU解析PDF
        file_path = Path(APP_ROOT / "docs" / doc_name)
        logger.info(f"正在解析 PDF 文件: {file_path}")
        result = self._mineru.extract(str(file_path))

        # 2.使用大模型优化Markdown
        logger.info("正在请求大模型优化 Markdown 结构...")
        response = self._model.invoke(
            [
                {"role": "system", "content": MARKDOWN_OPTIMIZATION_PROMPT},
                {"role": "user", "content": result.markdown},
            ]
        )
        return response.content

    # 文档切分部分（抽取成一个函数）
    def _chunk(
        self,
        markdown: str,
        doc_name: str,
    ) -> tuple[list[PlantParentChunk], list[Document]]:
        # 1.按照Markdown标题切分父块
        sections = self._markdown_splitter.split_text(markdown)
        parent_chunks: list[PlantParentChunk] = []
        child_chunks: list[Document] = []

        # 2.遍历父块，继续切分子块
        for section in sections:
            section_path = list(section.metadata.values())
            section_header_str = " -> ".join(section_path)
            
            parent = PlantParentChunk(
                id=str(uuid4()),
                doc_name=doc_name,
                section_path=section_header_str,
                content=section.page_content,
            )
            parent_chunks.append(parent)

            # 子块通过 parent_id 关联父块
            section.metadata = {
                "doc_name": doc_name,
                "parent_id": parent.id,
            }
            children = self._child_splitter.split_documents([section])

            # 把章节路径拼接到子块正文中，补充语义上下文
            section_header = section_header_str + "\n"
            for child in children:
                child.page_content = section_header + child.page_content
            child_chunks.extend(children)

        return parent_chunks, child_chunks

    def _save_child_chunks(
        self,
        doc_name: str,
        child_chunks: list[Document],
    ) -> None:
        # Collection存在时，先删除该文档的旧子块
        if self._vector_store.client.has_collection(
            self._vector_store.collection_name
        ):
            self._vector_store.delete(expr=f'doc_name == "{doc_name}"')
        # 再新增子块
        self._vector_store.add_documents(child_chunks)

    async def _save_parent_chunks(
        self,
        doc_name: str,
        parent_chunks: list[PlantParentChunk],
    ) -> None:
        async with AsyncSessionFactory() as session:
            async with session.begin():
                repository = ParentChunkRepository(session)
                # 删除旧父块
                await repository.delete_by_doc_name(doc_name)
                # 添加新父块
                repository.add_all(parent_chunks)

    def close(self):
        """关闭mineru连接"""
        self._mineru.close()