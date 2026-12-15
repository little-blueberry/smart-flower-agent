from src.plant_agent.common.schemas import BaseSchema
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field , field_validator , model_validator
from typing import Any, Literal

class ChatThreadTitle(BaseModel):
    """聊天会话标题"""

    title: str = Field(default="新对话", max_length=200, description="会话标题")

    # 这些注释 表示如果有值要传入，先执行注释中的对传入值进行处理的代码，之后再将值传入pydantic类型
    @field_validator("title",mode="before")
    @classmethod
    def normalize_title(cls,value:str) -> str:
        return value.strip()    # 自动对值进行 去空格 处理后 在传入值



class ChatThreadCreate(ChatThreadTitle):  # 只要是传入的是请求体 就需要定义schema
    """创建会话请求体（继承基础校验）"""
    # 文档中说 title 选填，默认"新对话"，我们在 Base 里已经用 default 设置了 直接继承ChatThreadTitle
    # ^(chat|diagnosis)$ 正则表达式 ^ 表示字符串开始，$ 表示字符串结束 表示这里面的值只能是 chat 或者 diagnosis
    session_type: str = Field(default="chat", pattern="^(chat|diagnosis)$", description="chat(默认)/diagnosis")   


# 3. 响应体（继承 标题基类 + BaseSchema）
# 因为响应体需要从数据库读取对象，所以它必须继承 BaseSchema
class ChatThreadResponse(BaseSchema):
    """会话响应"""
    id: int  # 或者 str
    session_uuid: str
    title: str | None
    session_type: str
    env_profile: dict | None = None
    message_count: int
    last_message_at: datetime | None = None
    created_at: datetime



"""=================================================================================="""


# ========================= 会话列表 =========================

class ChatThreadListItem(BaseSchema):
    """会话列表项：在会话基础信息上补充「最后一条消息预览」"""

    id: int
    session_uuid: str
    title: str | None = None
    session_type: str
    message_count: int
    last_message_preview: str | None = Field(default=None, description="最后一条消息的前 50 个字")
    last_message_at: datetime | None = None
    is_pinned: bool = False
    created_at: datetime


# ========================= 历史消息 =========================

class ChatMessageItem(BaseSchema):
    """单条历史消息（前端直接按 items 顺序渲染即可，已按时间正序）"""

    id: int
    role: str
    content: str | None = None
    content_type: str = "text"
    image_urls: list[str] = Field(default_factory=list)
    intent: str | None = None
    references: list[dict] | None = Field(default=None, description="RAG 引用，对应 references_json")
    followup: dict | None = Field(default=None, description="环境追问，对应 followup_json")
    created_at: datetime


class ChatSessionBrief(BaseSchema):
    """历史消息响应里附带的会话摘要（前端用于恢复追问表单）"""

    id: int
    session_uuid: str
    title: str | None = None
    env_profile: dict | None = None


class ChatHistoryResponse(BaseModel):
    """历史消息响应：游标翻页 + 会话信息"""

    session: ChatSessionBrief
    items: list[ChatMessageItem] = Field(default_factory=list)
    has_more: bool = Field(default=False, description="是否还有更早的消息")
    next_before_id: int | None = Field(default=None, description="下一页游标，传给 before_id")


# ========================= 重命名 / 置顶 =========================

class ChatThreadUpdate(BaseModel):
    """更新会话请求体：两个字段都是可选的，但至少传一个"""

    title: str | None = Field(default=None, min_length=1, max_length=100, description="新标题")
    is_pinned: bool | None = Field(default=None, description="是否置顶")

    @field_validator("title", mode="before")
    @classmethod
    def normalize_title(cls, value):
        # 先去掉首尾空格，再交给 pydantic 校验长度
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def check_at_least_one_field(self):
        if self.title is None and self.is_pinned is None:
            raise ValueError("title 与 is_pinned 至少提供一个")
        return self


class ChatThreadUpdateResponse(BaseModel):
    """更新会话后的精简响应"""

    id: int
    title: str | None
    is_pinned: bool



