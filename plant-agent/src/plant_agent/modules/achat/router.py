from typing import Annotated

from sqlalchemy.ext.asyncio import AsyncSession
from fastapi.sse import EventSourceResponse, ServerSentEvent
from fastapi import APIRouter, Depends, Request, Header
from src.plant_agent.infra.database import get_session
from .schemas import ChatRequest
from .service import ChatService

router = APIRouter(prefix="/api/v1/chat", tags=["与AI对话接口"])

# 封装一下 get service ，下面使用依赖注入
def get_chat_service(
    request: Request,  # Request中又FastAPI的全局变量app（也就是state） 可以拿到在main中初始化的state
    session: AsyncSession = Depends(get_session)
):
    # 1.创建ChatService
    agent = request.app.state.agent
    return ChatService(session, agent)

@router.post("",response_class=EventSourceResponse)
async def chat(
    request: ChatRequest,
    user_id: Annotated[int, Header(alias="x-user-id")],
    service: ChatService=Depends(get_chat_service)
):
    # 非流式调用
    # # 1.调用
    # response = await service.chat_stream(user_id, request)
    # # 2.返回
    # return response

    # 流式输出
    # Generator ， 使用yield不断生成内容，形成动态列表
    async for sse in service.chat_stream(user_id, request):
        yield sse


