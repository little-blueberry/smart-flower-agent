from sqlalchemy.ext.asyncio import AsyncSession

from src.plant_agent.common.schemas import PageData
from src.plant_agent.core.exceptions import PlantNotFoundError
from src.plant_agent.core.logging import get_logger
from .models import Plant, PlantCategory
from .repository import PlantRepository
from .schemas import (
    CategoryItemResp,
    CategoryListResp,
    PlantBriefResp,
    PlantCareResp,
    PlantCategoryBrief,
    PlantDetailResp,
    PlantListItemResp,
    PlantSearchItemResp,
    PlantSearchResp,
    PlantSort,
)

logger = get_logger(__name__)


class PlantService:
    # ==================== 分类 ====================

    @classmethod
    async def list_categories(
        cls, db: AsyncSession, with_children: bool = False
    ) -> CategoryListResp:
        """首页分类 Tab。

        with_children=False：只返回一级分类（首页 Tab 只需一层）；
        with_children=True ：返回一级分类，并把二级分类挂在 children 下。
        """
        # 1. 一次性查出所有启用的分类
        categories = await PlantRepository.list_active_categories(db)

        # 2. 先按 parent_id 分组，避免在循环里反复遍历
        children_map: dict[int, list[CategoryItemResp]] = {}
        for category in categories:
            if category.parent_id is not None:
                children_map.setdefault(category.parent_id, []).append(
                    cls._to_category_item(category)
                )

        # 3. 组装一级分类
        items: list[CategoryItemResp] = []
        for category in categories:
            if category.parent_id is not None:
                continue
            item = cls._to_category_item(category)
            if with_children:
                item.children = children_map.get(category.id, [])
            items.append(item)

        return CategoryListResp(items=items, total=len(items))

    # ==================== 植物列表 ====================

    @classmethod
    async def list_plants(
        cls,
        db: AsyncSession,
        *,
        category_id: int | None,
        keyword: str | None,
        is_indoor: bool | None,
        difficulty: int | None,
        sort: PlantSort,
        page: int,
        page_size: int,
    ) -> PageData[PlantListItemResp]:
        """首页植物卡片网格：分类筛选 + 关键词搜索 + 分页。"""
        category_ids: list[int] | None = None
        if category_id is not None:
            # 传的是一级分类时，把它的二级分类一起纳入筛选范围
            child_ids = await PlantRepository.list_child_category_ids(db, category_id)
            category_ids = [category_id, *child_ids]

        rows, total = await PlantRepository.list_plants(
            db,
            category_ids=category_ids,
            keyword=keyword,
            is_indoor=is_indoor,
            difficulty=difficulty,
            sort=sort,
            page=page,
            page_size=page_size,
        )

        items = [cls._to_list_item(plant, category_name) for plant, category_name in rows]

        return PageData[PlantListItemResp](
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            has_next=page * page_size < total,
        )

    # ==================== 植物详情 ====================

    @classmethod
    async def get_detail(cls, db: AsyncSession, plant_id: int) -> PlantDetailResp:
        """详情页数据：基础信息 + 养护参数 + 相关推荐。"""
        # 1. 查询植物与分类
        row = await PlantRepository.get_by_id(db, plant_id)
        if row is None:
            raise PlantNotFoundError()
        plant, category = row

        # 2. 先取相关推荐，再累加浏览量（避免更新失败影响后续查询）
        related = await PlantRepository.list_related(
            db, plant.category_id, plant.id, limit=4
        )

        # 3. 浏览量 +1：属于"锦上添花"的副作用，失败只记日志，不影响详情返回
        view_count = plant.view_count
        try:
            await PlantRepository.increase_view_count(db, plant.id)
            view_count += 1
        except Exception as exc:  # noqa: BLE001 - 浏览量失败不应阻断主流程
            logger.warning("浏览量自增失败", plant_id=plant.id, error=str(exc))

        return cls._to_detail(plant, category, related, view_count)

    # ==================== 搜索联想 ====================

    @classmethod
    async def search(
        cls, db: AsyncSession, keyword: str, limit: int = 10
    ) -> PlantSearchResp:
        """搜索框联想：返回精简结果 + 是否可直达详情。"""
        plants = await PlantRepository.search(db, keyword, limit)

        items = [
            PlantSearchItemResp(
                id=str(plant.id),
                name=plant.name,
                alias=plant.alias,
                cover_image=plant.cover_image,
                is_indoor=plant.is_indoor,
            )
            for plant in plants
        ]

        # 名称完全相等的匹配项（可能不止一个，但正常数据只有一条）
        exact_matches = [plant for plant in plants if plant.name == keyword]

        return PlantSearchResp(
            items=items,
            exact_hit=bool(exact_matches),
            # 仅在"完全匹配且唯一"时给出直达 ID，避免把用户带到错误的植物
            suggest_jump_id=str(exact_matches[0].id) if len(exact_matches) == 1 else None,
        )

    # ==================== 私有转换方法 ====================

    @classmethod
    def _to_category_item(cls, category: PlantCategory) -> CategoryItemResp:
        """ORM -> 分类响应（显式赋值，避免触发异步懒加载）"""
        return CategoryItemResp(
            id=str(category.id),
            name=category.name,
            slug=category.slug,
            icon=category.icon,
            description=category.description,
            plant_count=category.plant_count,
        )

    @classmethod
    def _to_list_item(
        cls, plant: Plant, category_name: str | None
    ) -> PlantListItemResp:
        """ORM -> 列表项响应（分类名来自 join 查询，不是 ORM 关系属性）"""
        return PlantListItemResp(
            id=str(plant.id),
            name=plant.name,
            alias=plant.alias,
            cover_image=plant.cover_image,
            category_id=str(plant.category_id),
            category_name=category_name,
            is_indoor=plant.is_indoor,
            difficulty=plant.difficulty,
            summary=plant.summary,
            tags=plant.tags,
            view_count=plant.view_count,
        )

    @classmethod
    def _to_detail(
        cls,
        plant: Plant,
        category: PlantCategory,
        related: list[Plant],
        view_count: int,
    ) -> PlantDetailResp:
        """ORM -> 详情响应：把分散的养护字段收拢成 care 对象。"""
        return PlantDetailResp(
            id=str(plant.id),
            name=plant.name,
            alias=plant.alias,
            latin_name=plant.latin_name,
            category=PlantCategoryBrief(
                id=str(category.id),
                name=category.name,
                slug=category.slug,
            ),
            cover_image=plant.cover_image,
            gallery=plant.gallery,
            is_indoor=plant.is_indoor,
            difficulty=plant.difficulty,
            care=PlantCareResp(
                light=plant.light_requirement,
                water=plant.water_requirement,
                temperature=plant.temperature_range,
                humidity=plant.humidity,
                soil=plant.soil,
                fertilizer=plant.fertilizer,
            ),
            toxicity=plant.toxicity,
            air_purifying=plant.air_purifying,
            summary=plant.summary,
            description=plant.description,
            care_calendar=plant.care_calendar,
            tags=plant.tags,
            view_count=view_count,
            related=[
                PlantBriefResp(
                    id=str(item.id),
                    name=item.name,
                    cover_image=item.cover_image,
                )
                for item in related
            ],
            created_at=plant.created_at,
        )
