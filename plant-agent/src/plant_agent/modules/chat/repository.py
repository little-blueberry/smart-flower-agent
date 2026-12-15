from sqlalchemy.ext.asyncio import AsyncSession 
from sqlalchemy import func, select, update
from uuid import UUID
from src.plant_agent.modules.chat.models import ChatMessage, ChatSession
from .exceptions import ChatThreadNotFoundError

class ChatThreadRepository:

    def __init__(self, session: AsyncSession):
        self.session = session

    # async def add(self ,user_id: int, title: str)-> ChatThread:
    #     chat_thread = ChatThread(user_id=user_id, title=title)
    #     self.session.add(chat_thread)
    #     return chat_thread

    # 新增会话
    # 这里的和上面不同的是 add() 只负责将对象加入当前Session ， 事物由Service统一管理
    #也就是说repository只负责数据操作 （数据库的增删改查）
    async def add(self, chat_thread: ChatSession):
        self.session.add(chat_thread)

    # ==================== 查询 ====================

    async def list_threads(
        self,
        user_id: int,
        keyword: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[ChatSession], int]:
        """分页查询当前用户的会话：置顶优先，其次按最后消息时间倒序"""
        # 1. 组装过滤条件（列表与 count 共用，保证分页总数准确）
        conditions = [ChatSession.user_id == user_id, ChatSession.status == 1]
        if keyword:
            conditions.append(ChatSession.title.contains(keyword))

        # 2. 查询当前页
        stmt = (
            select(ChatSession)
            .where(*conditions)
            .order_by(
                ChatSession.is_pinned.desc(),          # 置顶的排前面
                ChatSession.last_message_at.desc(),    # 最近聊过的靠前（NULL 在 MySQL 中排最后）
                ChatSession.id.desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        threads = list((await self.session.execute(stmt)).scalars().all())

        # 3. 统计总数
        count_stmt = select(func.count()).select_from(ChatSession).where(*conditions)
        total = int((await self.session.execute(count_stmt)).scalar_one())
        return threads, total

    async def get_thread(self, session_id: int, user_id: int) -> ChatSession | None:
        """按 ID + 归属人查询会话；同时过滤软删除，避免看到已删除会话"""
        stmt = select(ChatSession).where(
            ChatSession.id == session_id,
            ChatSession.user_id == user_id,
            ChatSession.status == 1,
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_last_messages(self, session_ids: list[int]) -> dict[int, ChatMessage]:
        """批量查询每个会话的最后一条消息，避免列表接口出现 N+1 查询。

        先用 GROUP BY 求出每个会话的最大消息 ID，再回表取内容。
        """
        if not session_ids:
            return {}

        sub = (
            select(
                ChatMessage.session_id.label("sid"),
                func.max(ChatMessage.id).label("max_id"),
            )
            .where(ChatMessage.session_id.in_(session_ids), ChatMessage.status == 1)
            .group_by(ChatMessage.session_id)
            .subquery()
        )
        stmt = select(ChatMessage).join(sub, ChatMessage.id == sub.c.max_id)
        rows = (await self.session.execute(stmt)).scalars().all()
        return {message.session_id: message for message in rows}

    async def list_messages(
        self, session_id: int, before_id: int | None, limit: int
    ) -> list[ChatMessage]:
        """按游标查询历史消息：倒序取 limit+1 条，多取的一条用于判断 has_more"""
        stmt = select(ChatMessage).where(
            ChatMessage.session_id == session_id,
            ChatMessage.status == 1,
        )
        if before_id is not None:
            stmt = stmt.where(ChatMessage.id < before_id)

        stmt = stmt.order_by(ChatMessage.id.desc()).limit(limit + 1)
        return list((await self.session.execute(stmt)).scalars().all())

    # ==================== 更新 / 删除 ====================

    async def update_thread(
        self, session_id: int, user_id: int, values: dict
    ) -> ChatSession:
        """重命名 / 置顶会话。

        用 UPDATE ... WHERE id AND user_id 一步完成"校验归属 + 修改"，
        rowcount 为 0 说明会话不存在或不属于当前用户，直接抛业务异常。
        """
        async with self.session.begin():
            result = await self.session.execute(
                update(ChatSession)
                .where(
                    ChatSession.id == session_id,
                    ChatSession.user_id == user_id,
                    ChatSession.status == 1,
                )
                .values(**values)
            )
            if result.rowcount == 0:
                raise ChatThreadNotFoundError()
            return await self.session.get(ChatSession, session_id)

    async def soft_delete_thread(self, session_id: int, user_id: int) -> None:
        """软删除会话：只把 status 置 0，消息保留（便于事后审计/恢复）"""
        async with self.session.begin():
            result = await self.session.execute(
                update(ChatSession)
                .where(
                    ChatSession.id == session_id,
                    ChatSession.user_id == user_id,
                    ChatSession.status == 1,
                )
                .values(status=0)
            )
            if result.rowcount == 0:
                raise ChatThreadNotFoundError()

    # ==================== 消息 ====================

    async def add_message(self, message: ChatMessage) -> None:
        """新增一条消息（仅 add，事务由 service 控制）"""
        self.session.add(message)

    async def flush(self) -> None:
        """把挂起的 SQL 立即发送到数据库，主要用于拿到自增主键"""
        await self.session.flush()

    async def required_owner(self, user_id: int, session_id: int) -> ChatSession | None:
        """兼容旧代码的校验方法：查会话并校验归属"""
        return await self.get_thread(session_id, user_id)
    
    async def add_message_and_flush(self, message: ChatMessage) -> ChatMessage:
        """新增一条消息并立即 flush，拿到自增 ID"""
        self.session.add(message)
        await self.session.flush()
        return message

    async def update_session_after_chat(
        self,
        thread: ChatSession,
        ai_content: str,
        latency_ms: int,
        chitchat_count: int = 0,
    ) -> None:
        """流式结束后更新会话统计信息"""
        from datetime import datetime
        thread.message_count += 2
        thread.last_message_at = datetime.now()
        await self.session.commit()
