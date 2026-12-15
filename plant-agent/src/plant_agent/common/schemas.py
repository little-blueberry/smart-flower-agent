from typing import Generic, TypeVar, Optional, List
from pydantic import BaseModel, Field , ConfigDict

class BaseSchema(BaseModel):
    # from_attributes=True：允许直接用 ORM 对象（如 User/Plant）构造响应模型
    # coerce_numbers_to_str=True：数据库的 BIGINT 主键是 int，而对外 JSON 统一用字符串，
    # 开启后 pydantic 会自动把 int 转成 str，避免前端 JavaScript 大整数精度丢失
    model_config = ConfigDict(from_attributes=True, coerce_numbers_to_str=True)


# 1. 定义泛型变量 T，代表未来的任意数据类型（比如植物、用户、聊天记录）
T = TypeVar("T")

# ==========================================
# 核心外壳：统一响应结构
# 对应你截图里的 {"code": 0, "message": "ok", "data": {...}}
# ==========================================
class ResponseModel(BaseModel, Generic[T]):
    code: int = Field(default=0)          # 业务状态码，0代表成功
    message: str = Field(default="ok")    # 提示信息，比如 "登录成功"
    data: Optional[T] = Field(default=None) # 真正的核心数据（可以是单个对象，也可以是下面这种分页对象）
    request_id: Optional[str] = Field(default=None) # 链路追踪ID

# ==========================================
# 补充结构：分页数据结构
# 对应你截图里的 {"items": [], "total": 128...}
# ==========================================
class PageData(BaseModel, Generic[T]):
    items: List[T] = Field(default=[])    # 当前页的数据列表
    total: int = Field(default=0)         # 数据库里的总条数
    page: int = Field(default=1)          # 当前是第几页
    page_size: int = Field(default=20)    # 每页显示多少条
    has_next: bool = Field(default=False) # 前端用来判断是否还有下一页