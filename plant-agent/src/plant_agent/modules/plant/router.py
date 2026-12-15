from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.plant_agent.common.schemas import PageData, ResponseModel
from src.plant_agent.infra.database import get_session
from .schemas import (
    CategoryListResp,
    PlantDetailResp,
    PlantListItemResp,
    PlantSearchResp,
    PlantSort,
)
from .service import PlantService

# 分类与植物都属于"百科"能力，放在同一个路由模块里，共用 /api/v1 前缀
router = APIRouter(prefix="/api/v1", tags=["植物百科"])


@router.get(
    "/categories",
    response_model=ResponseModel[CategoryListResp],
    summary="植物分类列表",
)
async def list_categories(
    with_children: bool = Query(False, description="是否返回二级分类"),
    db: AsyncSession = Depends(get_session),
):
    """首页分类 Tab 数据，包含每个分类下的植物数量"""
    result_data = await PlantService.list_categories(db, with_children)
    return ResponseModel(code=0, message="ok", data=result_data)


# ⚠️ 注意：/plants/search 必须声明在 /plants/{plant_id} 之前，
# 否则 FastAPI 会把 "search" 当成 plant_id 去校验（导致 422）。
@router.get(
    "/plants/search",
    response_model=ResponseModel[PlantSearchResp],
    summary="植物名称搜索（联想直达）",
)
async def search_plants(
    q: str = Query(..., min_length=1, max_length=50, description="搜索关键词"),
    limit: int = Query(10, ge=1, le=20, description="返回条数上限"),
    db: AsyncSession = Depends(get_session),
):
    """输入名称即时联想，名称完全匹配且唯一时返回 suggest_jump_id 供前端直达详情"""
    result_data = await PlantService.search(db, q, limit)
    return ResponseModel(code=0, message="ok", data=result_data)


@router.get(
    "/plants",
    response_model=ResponseModel[PageData[PlantListItemResp]],
    summary="植物列表（分类筛选 + 搜索 + 分页）",
)
async def list_plants(
    category_id: int | None = Query(None, description="分类 ID，不传表示全部"),
    keyword: str | None = Query(None, max_length=50, description="名称/别名关键词"),
    is_indoor: bool | None = Query(None, description="是否只看适合家养的"),
    difficulty: int | None = Query(None, ge=1, le=3, description="养护难度：1新手 2一般 3进阶"),
    sort: PlantSort = Query("default", description="排序：default/newest/popular"),
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页条数"),
    db: AsyncSession = Depends(get_session),
):
    """首页植物卡片网格数据"""
    result_data = await PlantService.list_plants(
        db,
        category_id=category_id,
        keyword=keyword,
        is_indoor=is_indoor,
        difficulty=difficulty,
        sort=sort,
        page=page,
        page_size=page_size,
    )
    return ResponseModel(code=0, message="ok", data=result_data)


@router.get(
    "/plants/{plant_id}",
    response_model=ResponseModel[PlantDetailResp],
    summary="植物详情",
)
async def get_plant_detail(
    plant_id: int,
    db: AsyncSession = Depends(get_session),
):
    """详情页数据：图集、养护参数、详细介绍、相关推荐"""
    result_data = await PlantService.get_detail(db, plant_id)
    return ResponseModel(code=0, message="ok", data=result_data)
