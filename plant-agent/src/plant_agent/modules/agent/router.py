from typing import Annotated

from sse_starlette.sse import EventSourceResponse

from fastapi import APIRouter, Depends, Header, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from src.plant_agent.common.schemas import ResponseModel
from src.plant_agent.infra.database import get_session
from .schemas import AgentChatRequset
from .service import AgentChatService

router = APIRouter(prefix="/api/v1/agent", tags=["Agent 核心对话"])


def get_service(
    request: Request, session: AsyncSession = Depends(get_session)
) -> AgentChatService:
    """构造对话 Service：agent 取 lifespan 中挂到 app.state 的编译结果"""
    return AgentChatService(session=session, agent=request.app.state.agent)


@router.post("/chat", summary="Agent 对话（文字/图片，支持流式）", response_model=None)
async def agent_chat(
    request: AgentChatRequset,
    user_id: Annotated[int, Header(alias="x-user-id")],
    service: AgentChatService = Depends(get_service),
):
    """统一对话入口：同时兼容 JSON 与 multipart，两种入参最终都转成 AgentChatReq"""
    # 1. 按 Content-Type 解析请求体
    # chat_request, files = await _parse_chat_request(request)
    files = []

    # 2. 流式：返回 SSE 文本流（token 边生成边下发）
    if request.stream:
        return EventSourceResponse(
            service.chat_stream(request, user_id, files),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",  # 关闭 Nginx 缓冲，保证 token 实时到达前端
            },
        )

    # 3. 非流式：一次性返回完整回答
    data = await service.chat(request, user_id, files)
    return ResponseModel(code=0, message="ok", data=data)


async def _parse_chat_request(request: Request) -> tuple[AgentChatRequset, list[UploadFile]]:
    """统一解析两种 Content-Type，返回「请求模型 + 待入库的图片文件」。

    - application/json：text + image_urls（前端先调 /upload/image 拿到地址）
    - multipart/form-data：text + images 文件数组（直接传二进制）
    """
    content_type = request.headers.get("content-type", "")

    # 1. JSON 入参：直接交给 Pydantic 校验
    if content_type.startswith("application/json"):
        payload = await request.json()
        files: list[UploadFile] = []
    else:
        # 2. multipart 入参：表单字段都是字符串，先手工转换再交给同一个模型校验
        form = await request.form()
        files = [item for item in form.getlist("images") if isinstance(item, UploadFile)]
        payload = {
            "session_id": form.get("session_id") or None,   # 空字符串按"不传"处理
            "text": form.get("text") or None,
            "stream": str(form.get("stream", "true")).lower() not in ("false", "0"),
        }

    # 3. 手动校验时抛的是 pydantic.ValidationError，转成 FastAPI 的 RequestValidationError，
    #    才能被 main.py 里的校验异常处理器接住，统一返回 422 / 42200
    try:
        return AgentChatRequset.model_validate(payload), files
    except ValidationError as exc:
        # include_context=False：错误里可能带 ValueError 对象，直接返回会 JSON 序列化失败
        errors = exc.errors(
            include_url=False, include_input=False, include_context=False
        )
        raise RequestValidationError(errors) from exc
