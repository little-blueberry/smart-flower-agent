from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Plant, PlantCategory
from .schemas import PlantSort


class PlantRepository:
    """植物百科的数据访问层：只负责拼 SQL，不写业务判断。"""

    # ==================== 分类 ====================

    @staticmethod
    async def list_active_categories(db: AsyncSession) -> list[PlantCategory]:
        """查询所有启用的分类，按 sort_order 升序（首页 Tab 顺序）"""
        result = await db.execute(
            select(PlantCategory)
            .where(PlantCategory.is_active.is_(True))
            .order_by(PlantCategory.sort_order.asc(), PlantCategory.id.asc())
        )
        return list(result.scalars().all())

    @staticmethod
    async def list_child_category_ids(db: AsyncSession, parent_id: int) -> list[int]:
        """查询某个一级分类下的所有二级分类 ID（用于把父分类筛选展开成 IN 查询）"""
        result = await db.execute(
            select(PlantCategory.id).where(PlantCategory.parent_id == parent_id)
        )
        return list(result.scalars().all())

    # ==================== 植物列表 ====================

    @staticmethod
    async def list_plants(
        db: AsyncSession,
        *,
        category_ids: list[int] | None,
        keyword: str | None,
        is_indoor: bool | None,
        difficulty: int | None,
        sort: PlantSort,
        page: int,
        page_size: int,
    ) -> tuple[list[tuple[Plant, str | None]], int]:
        """分页查询植物列表，返回 (植物+分类名的行, 总条数)。

        说明：
            1. 只查 status=1（已发布）的植物；
            2. category_ids 为空表示不按分类过滤；
            3. 关键词用 LIKE 同时匹配名称与别名，避免依赖全文索引的部署差异。
        """
        # 1. 组装过滤条件（列表与 count 共用同一份，保证分页总数准确）
        conditions = [Plant.status == 1]
        if category_ids:
            conditions.append(Plant.category_id.in_(category_ids))
        if keyword:
            conditions.append(
                Plant.name.contains(keyword) | Plant.alias.contains(keyword)
            )
        if is_indoor is not None:
            conditions.append(Plant.is_indoor.is_(is_indoor))
        if difficulty is not None:
            conditions.append(Plant.difficulty == difficulty)

        # 2. 排序规则
        order_by = {
            "newest": (Plant.created_at.desc(), Plant.id.desc()),
            "popular": (Plant.view_count.desc(), Plant.id.desc()),
            # 默认：适合家养的优先，其次按 id 倒序（新录入的靠前）
            "default": (Plant.is_indoor.desc(), Plant.id.desc()),
        }[sort]

        # 3. 关联分类表取分类名，省去前端二次请求
        stmt = (
            select(Plant, PlantCategory.name)
            .join(PlantCategory, Plant.category_id == PlantCategory.id)
            .where(*conditions)
            .order_by(*order_by)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        rows = (await db.execute(stmt)).all()

        # 4. 统计总数
        count_stmt = select(func.count()).select_from(Plant).where(*conditions)
        total = int((await db.execute(count_stmt)).scalar_one())

        return [(row[0], row[1]) for row in rows], total

    # ==================== 植物详情 ====================

    @staticmethod
    async def get_by_id(
        db: AsyncSession, plant_id: int
    ) -> tuple[Plant, PlantCategory] | None:
        """按主键查询已发布植物，并连带返回所属分类"""
        result = await db.execute(
            select(Plant, PlantCategory)
            .join(PlantCategory, Plant.category_id == PlantCategory.id)
            .where(Plant.id == plant_id, Plant.status == 1)
        )
        row = result.first()
        return (row[0], row[1]) if row else None

    @staticmethod
    async def get_exact_by_name(db: AsyncSession, name: str) -> Plant | None:
        """按名称精确查询（Agent 识别出植物名后，用来对齐库内植物）"""
        result = await db.execute(
            select(Plant).where(Plant.name == name, Plant.status == 1)
        )
        return result.scalars().first()

    @staticmethod
    async def increase_view_count(db: AsyncSession, plant_id: int) -> None:
        """浏览量 +1。

        用 SQL 表达式 view_count = view_count + 1 让数据库原子自增，
        避免"先读后写"在并发场景下互相覆盖。
        """
        await db.execute(
            update(Plant)
            .where(Plant.id == plant_id)
            .values(view_count=Plant.view_count + 1)
        )
        await db.commit()

    @staticmethod
    async def list_related(
        db: AsyncSession, category_id: int, exclude_id: int, limit: int = 4
    ) -> list[Plant]:
        """查询同分类下的其它植物，用于详情页"相关推荐" """
        result = await db.execute(
            select(Plant)
            .where(
                Plant.category_id == category_id,
                Plant.id != exclude_id,
                Plant.status == 1,
            )
            .order_by(Plant.view_count.desc(), Plant.id.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    # ==================== 搜索联想 ====================

    @staticmethod
    async def search(db: AsyncSession, keyword: str, limit: int) -> list[Plant]:
        """按名称/别名模糊搜索，完全匹配的排在前面"""
        result = await db.execute(
            select(Plant)
            .where(
                Plant.status == 1,
                Plant.name.contains(keyword) | Plant.alias.contains(keyword),
            )
            .order_by((Plant.name == keyword).desc(), Plant.view_count.desc())
            .limit(limit)
        )
        return list(result.scalars().all())
