from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from src.plant_agent.common.schemas import BaseSchema

# 列表排序方式：default 默认（家养优先）/ newest 最新 / popular 最热
PlantSort = Literal["default", "newest", "popular"]


# ========================= 分类 =========================

class CategoryItemResp(BaseSchema):
    id: str
    name: str
    slug: str
    icon: str | None = None
    description: str | None = None
    plant_count: int = 0
    children: list["CategoryItemResp"] = Field(
        default_factory=list, description="二级分类，with_children=true 时才填充"
    )


# 自引用模型需要显式重建，否则 pydantic 无法解析 "CategoryItemResp" 字符串注解
CategoryItemResp.model_rebuild()


class CategoryListResp(BaseModel):
    items: list[CategoryItemResp] = Field(default_factory=list)
    total: int = 0


# ========================= 植物列表 =========================

class PlantListItemResp(BaseSchema):
    id: str
    name: str
    alias: str | None = None
    cover_image: str
    category_id: str
    category_name: str | None = None
    is_indoor: bool
    difficulty: int
    summary: str | None = None
    tags: list[str] | None = None
    view_count: int = 0


# ========================= 植物详情 =========================

class PlantCategoryBrief(BaseSchema):
    id: str
    name: str
    slug: str


class PlantCareResp(BaseModel):
    """把主表里分散的养护字段收拢成一个对象，前端直接渲染"养护卡片"。"""

    light: str | None = None
    water: str | None = None
    temperature: str | None = None
    humidity: str | None = None
    soil: str | None = None
    fertilizer: str | None = None


class PlantBriefResp(BaseSchema):
    """相关推荐用的精简结构（只要够渲染一张小卡片即可）"""

    id: str
    name: str
    cover_image: str


class PlantDetailResp(BaseSchema):
    id: str
    name: str
    alias: str | None = None
    latin_name: str | None = None
    category: PlantCategoryBrief | None = None
    cover_image: str
    gallery: list[str] | None = None
    is_indoor: bool
    difficulty: int
    care: PlantCareResp
    toxicity: str | None = None
    air_purifying: bool = False
    summary: str | None = None
    description: str | None = None
    care_calendar: dict | None = None
    tags: list[str] | None = None
    view_count: int = 0
    related: list[PlantBriefResp] = Field(default_factory=list)
    created_at: datetime


# ========================= 搜索联想 =========================

class PlantSearchItemResp(BaseSchema):
    id: str
    name: str
    alias: str | None = None
    cover_image: str
    is_indoor: bool


class PlantSearchResp(BaseModel):
    items: list[PlantSearchItemResp] = Field(default_factory=list)
    exact_hit: bool = Field(default=False, description="是否存在与关键词完全同名的植物")
    suggest_jump_id: str | None = Field(
        default=None, description="名称完全匹配且结果唯一时返回，前端可回车直达详情"
    )
