from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from src.plant_agent.common.schemas import PageData
from src.plant_agent.modules.chat.repository import ChatThreadRepository
from src.plant_agent.modules.chat.models import ChatMessage, ChatSession
from .exceptions import ChatThreadNotFoundError
from langchain_core.messages import AIMessage, HumanMessage
import uuid
from langgraph.graph.state import CompiledStateGraph
from src.plant_agent.modules.chat.schemas import (
    ChatHistoryResponse,
    ChatMessageItem,
    ChatSessionBrief,
    ChatThreadListItem,
)
from src.plant_agent.core.logging import get_logger
logger = get_logger(__name__)


class ChatThreadService:

    def __init__(self, session: AsyncSession ,agent: CompiledStateGraph) -> None:
        self.repository = ChatThreadRepository(session)
        self.session = session
        self.agent = agent

    async def add(self , user_id: int , title: str,session_type:str)->ChatSession:
        # 对service的补充，让repository里面只进行增删改查的数据操作，service里面放业务
        # 用上下文管理器，开启事物，运行完成，自动commit，出现异常，自动rollback
        async with self.session.begin():  # 在service里面开启业务而不是在repository里面开启可以保证service里面的操作是一个事务，保证service里面的操作同事成功或同时失败
            # 创建一个对象，对象 映射 到数据库 一条数据
            chat_thread = ChatSession(
                user_id=user_id , 
                title=title,
                session_type=session_type, # 选填 model 中已经设定了 如果没有传参则自动为chat
                session_uuid=uuid.uuid4().hex
            )
            # 新增对象，就是插入一条数据
            await self.repository.add(chat_thread)
            await self.session.flush() 
        # 推出with块之后 事务自动commit
        # refresh 一次：把 id、created_at 这类由数据库生成的字段取回来，
        # 否则序列化响应时访问这些字段会触发异步懒加载而报 MissingGreenlet
        await self.session.refresh(chat_thread)
        return chat_thread

    async def list_threads(
        self,
        user_id: int,
        page: int = 1,
        page_size: int = 20,
        keyword: str | None = None,
    ) -> PageData[ChatThreadListItem]:
        """会话列表：置顶优先 + 最近消息倒序 + 关键词搜标题"""
        # 1. 分页查询会话
        threads, total = await self.repository.list_threads(
            user_id, keyword, page, page_size
        )

        # 2. 一次性查出这一页所有会话的最后一条消息，避免逐条查询
        last_messages = await self.repository.list_last_messages(
            [thread.id for thread in threads]
        )

        # 3. 组装列表项（预览文案截断到 50 字，去掉换行，避免卡片撑开）
        items = [
            ChatThreadListItem(
                id=thread.id,
                session_uuid=thread.session_uuid,
                title=thread.title,
                session_type=thread.session_type,
                message_count=thread.message_count,
                last_message_preview=self._make_preview(
                    last_messages.get(thread.id)
                ),
                last_message_at=thread.last_message_at,
                is_pinned=thread.is_pinned,
                created_at=thread.created_at,
            )
            for thread in threads
        ]

        return PageData[ChatThreadListItem](
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            has_next=page * page_size < total,
        )

    async def get_history(
        self,
        session_id: int,
        user_id: int,
        before_id: int | None = None,
        limit: int = 20,
    ) -> ChatHistoryResponse:
        """历史消息：按游标向前翻页（上滑加载更多）"""
        # 1. 校验会话存在且属于当前用户（不存在与不属于统一返回同一个错误，防止枚举）
        thread = await self.repository.get_thread(session_id, user_id)
        if thread is None:
            raise ChatThreadNotFoundError()

        # 2. 多取一条用于判断是否还有更早的消息
        rows = await self.repository.list_messages(session_id, before_id, limit)
        has_more = len(rows) > limit
        rows = rows[:limit]

        # 3. 数据库按 id 倒序取出，这里反转成正序，前端可直接渲染
        rows.reverse()
        items = [self._build_message_item(message) for message in rows]

        return ChatHistoryResponse(
            session=ChatSessionBrief(
                id=thread.id,
                session_uuid=thread.session_uuid,
                title=thread.title,
                env_profile=thread.env_profile,
            ),
            items=items,
            has_more=has_more,
            next_before_id=items[0].id if items else None,
        )

    async def update_thread(
        self,
        session_id: int,
        user_id: int,
        title: str | None = None,
        is_pinned: bool | None = None,
    ) -> ChatSession:
        """重命名 / 置顶：只更新前端实际传了的字段"""
        # 1. 过滤掉 None，避免把没传的字段清空
        values = {}
        if title is not None:
            values["title"] = title
        if is_pinned is not None:
            values["is_pinned"] = is_pinned

        # 2. 交给 repository 完成"校验归属 + 更新"
        return await self.repository.update_thread(session_id, user_id, values)

    async def delete_thread(self, session_id: int, user_id: int) -> None:
        """删除会话（软删除，消息保留）"""
        await self.repository.soft_delete_thread(session_id, user_id)

    # ==================== 私有转换方法 ====================

    @staticmethod
    def _make_preview(message: ChatMessage | None) -> str | None:
        """把最后一条消息压成一行摘要，供会话列表展示"""
        if message is None or not message.content:
            return None
        return message.content.replace("\n", " ").strip()[:50]

    @staticmethod
    def _build_message_item(message: ChatMessage) -> ChatMessageItem:
        """ORM -> 历史消息项：数据库里是 *_json 字段，对外暴露更直观的名字"""
        return ChatMessageItem(
            id=message.id,
            role=message.role,
            content=message.content,
            content_type=message.content_type,
            image_urls=message.image_urls or [],
            intent=message.intent,
            references=message.references_json,
            followup=message.followup_json,
            created_at=message.created_at,
        )