from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.plant_agent.modules.chat.models import DiagnosisRecord
from src.plant_agent.modules.plant.models import Plant


class DiagnosisRepository:
    """诊断记录的数据访问层。"""

    @staticmethod
    async def create(db: AsyncSession, record: DiagnosisRecord) -> DiagnosisRecord:
        """新增一条诊断记录"""
        db.add(record)
        await db.commit()
        await db.refresh(record)
        return record

    @staticmethod
    async def get_by_id(
        db: AsyncSession, record_id: int
    ) -> tuple[DiagnosisRecord, str | None] | None:
        """按主键查询诊断记录，并连带返回植物名称（未匹配到植物时为 None）"""
        result = await db.execute(
            select(DiagnosisRecord, Plant.name)
            .outerjoin(Plant, DiagnosisRecord.plant_id == Plant.id)
            .where(DiagnosisRecord.id == record_id, DiagnosisRecord.status == 1)
        )
        row = result.first()
        return (row[0], row[1]) if row else None

    @staticmethod
    async def list_records(
        db: AsyncSession,
        *,
        user_id: int,
        plant_id: int | None,
        diagnosis_type: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[tuple[DiagnosisRecord, str | None]], int]:
        """分页查询某个用户的诊断历史，返回 (记录+植物名, 总条数)"""
        # 1. 组装过滤条件（必须带 user_id，防止越权看到他人记录）
        conditions = [DiagnosisRecord.user_id == user_id, DiagnosisRecord.status == 1]
        if plant_id is not None:
            conditions.append(DiagnosisRecord.plant_id == plant_id)
        if diagnosis_type:
            conditions.append(DiagnosisRecord.diagnosis_type == diagnosis_type)

        # 2. 查询当前页
        stmt = (
            select(DiagnosisRecord, Plant.name)
            .outerjoin(Plant, DiagnosisRecord.plant_id == Plant.id)
            .where(*conditions)
            .order_by(DiagnosisRecord.created_at.desc(), DiagnosisRecord.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        rows = (await db.execute(stmt)).all()

        # 3. 统计总数
        count_stmt = (
            select(func.count()).select_from(DiagnosisRecord).where(*conditions)
        )
        total = int((await db.execute(count_stmt)).scalar_one())

        return [(row[0], row[1]) for row in rows], total

    @staticmethod
    async def save(db: AsyncSession, record: DiagnosisRecord) -> DiagnosisRecord:
        """保存对已有记录的修改（目前只有用户反馈）"""
        db.add(record)
        await db.commit()
        await db.refresh(record)
        return record
