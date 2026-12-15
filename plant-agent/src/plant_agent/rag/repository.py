from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from src.plant_agent.rag.models import PlantParentChunk

# 父块的数据库读写
class ParentChunkRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def delete_by_doc_name(self, doc_name: str) -> None:
        """重新解析同名 PDF 时，先删除旧的父块"""
        await self.session.execute(
            delete(PlantParentChunk).where(PlantParentChunk.doc_name == doc_name)
        )

    def add_all(self, parent_chunks: list[PlantParentChunk]) -> None:
        self.session.add_all(parent_chunks)

    async def list_by_ids(self, ids: list[str]) -> list[PlantParentChunk]:
        """根据检索到的子块 parent_id, 批量查询父块"""
        result = await self.session.scalars(
            select(PlantParentChunk).where(PlantParentChunk.id.in_(ids))
        )
        return list(result.all())