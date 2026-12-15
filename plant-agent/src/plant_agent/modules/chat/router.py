from typing import Annotated
from fastapi import APIRouter, Depends, Header , Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import status
from src.plant_agent.common.schemas import PageData, ResponseModel

from src.plant_agent.infra.database import get_session
from src.plant_agent.modules.chat.schemas import (
    ChatHistoryResponse,
    ChatThreadCreate,
    ChatThreadListItem,
    ChatThreadResponse,
    ChatThreadUpdate,
    ChatThreadUpdateResponse,
)
from .service import ChatThreadService

router = APIRouter(prefix = "/api/v1/chat/sessions", tags=["会话管理的接口"])

def get_service(request: Request, session:AsyncSession = Depends(get_session))->ChatThreadService:
    """构造会话 Service：数据库会话按请求注入，Agent 取应用启动时挂到 state 上实例"""
    return ChatThreadService(
        session=session,
        agent=request.app.state.agent,
    )

# ResponseModel[] 泛型语法 统一外壳 里面定义了要返回的 code、message、data等
@router.post("", response_model=ResponseModel[ChatThreadResponse], status_code=status.HTTP_201_CREATED)
async def create_chat_thread(
    request: ChatThreadCreate,
    user_id: Annotated[int, Header(alias="x-user-id")], # annotated是一个注解，第一个值是参数类型，第二个是来源，来源于header中的x-user-id
    service:ChatThreadService = Depends(get_service),
):
    """创建会话"""
    # 传入 session_type
    chat_thread = await service.add(user_id, request.title, request.session_type)
    
    # 将 ORM 对象转为 Pydantic 对象，并用统一外壳包裹
    return ResponseModel(
        code=0,
        message="创建成功",
        data=ChatThreadResponse.model_validate(chat_thread)
    )


@router.get("", response_model=ResponseModel[PageData[ChatThreadListItem]])
async def list_chat_threads(
    user_id: Annotated[int, Header(alias="x-user-id")],
    page: int = Query(1, ge=1, description="页码，从 1 开始"),
    page_size: int = Query(20, ge=1, le=100, description="每页条数"),
    keyword: str | None = Query(None, max_length=50, description="标题关键词，可选"),
    service: ChatThreadService = Depends(get_service),
):
    """会话列表：置顶优先、最近聊天靠前，支持按标题搜关键词"""
    data = await service.list_threads(user_id, page, page_size, keyword)
    return ResponseModel(code=0, message="ok", data=data)


@router.get("/{session_id}/messages", response_model=ResponseModel[ChatHistoryResponse])
async def get_chat_history(
    session_id: int,
    user_id: Annotated[int, Header(alias="x-user-id")],
    before_id: int | None = Query(None, description="游标：只取 id 小于该值的消息，不传取最新"),
    limit: int = Query(20, ge=1, le=50, description="单页条数，最大 50"),
    service: ChatThreadService = Depends(get_service),
):
    """获取历史消息：按游标向前翻页，返回时已按时间正序排好"""
    data = await service.get_history(session_id, user_id, before_id, limit)
    return ResponseModel(code=0, message="ok", data=data)


@router.patch("/{session_id}", response_model=ResponseModel[ChatThreadUpdateResponse])
async def update_chat_thread(
    session_id: int,
    request: ChatThreadUpdate,
    user_id: Annotated[int, Header(alias="x-user-id")],
    service: ChatThreadService = Depends(get_service),
):
    """重命名 / 置顶会话（两个字段都可选，传哪个改哪个）"""
    chat_thread = await service.update_thread(
        session_id, user_id, request.title, request.is_pinned
    )
    return ResponseModel(
        code=0,
        message="ok",
        data=ChatThreadUpdateResponse(
            id=chat_thread.id,
            title=chat_thread.title,
            is_pinned=chat_thread.is_pinned,
        ),
    )


@router.delete("/{session_id}", response_model=ResponseModel[dict])
async def delete_chat_thread(
    session_id: int,
    user_id: Annotated[int, Header(alias="x-user-id")],
    service: ChatThreadService = Depends(get_service),
):
    """删除会话（软删除：会话隐藏，消息保留在库中）"""
    await service.delete_thread(session_id, user_id)
    return ResponseModel(code=0, message="已删除", data=None)
