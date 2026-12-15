# from langchain_core.messages import HumanMessage , AIMessage
# from langgraph.graph.state import CompiledStateGraph
# from sqlalchemy.ext.asyncio import AsyncSession
# from fastapi.sse import ServerSentEvent
# from collections.abc import AsyncIterator

# from src.plant_agent.modules.chat.schemas import ChatRequest
# from src.plant_agent.modules.chat.exceptions import ChatThreadNotFoundError
# from src.plant_agent.modules.chat.repository import ChatThreadRepository


# class ChatService:
#     def __init__(self, session: AsyncSession, agent: CompiledStateGraph):
#         self.repository = ChatThreadRepository(session)
#         self.agent = agent

#     async def chat_stream( self , user_id: int , request: ChatRequest) -> AsyncIterator[ServerSentEvent]:
#         """实现Agent流式对话的函数"""
#         # 1.校验会话是否属于当前用户
#         thread = await self.repository.required_owner(
#             user_id,
#             request.thread_id,
#         )
#         if thread is None:
#             raise ChatThreadNotFoundError()

#         # 2.调用Agent
#         # 2.1.消息输入 -- 组织消息  
#         _input = {"messages": [HumanMessage(content=request.message)]}
#         # 2.2.会话ID -- 组织config ， 实现会话记忆
#         config = {"configurable": {"thread_id": str(request.thread_id)}}
#         # 2.3.调用Agent  使用v3协议获取异步事件流
#         stream = await self.agent.astream_events(
#             input=_input,
#             config=config,  
#             version = "v3"    # 流式调用 要传入version
#         )

#         # 方式2、自定义stream  就是不使用官方的stream.messages，而是自定义stream的处理逻辑
#         async for event in stream:
#             method = event['method']
#             # 判断事件类型，可以是messages、interrupts等等
#             if method == 'messages':
#                 data = event['params']['data'][0]
#                 if isinstance(data, AIMessage):
#                     yield ServerSentEvent(data=data.text, event="message")
#                 elif data.get('delta') and data['delta'].get('text'):
#                     yield ServerSentEvent(data=data['delta'].get('text'), event="message")
#                 elif data.get('event') == 'message-start' and data.get('id'):
#                     # 第一个消息片段会传递Message的id
#                     final_message_id = data.get('id')


#             if method == 'custom':
#                     data = event["params"]["data"]
#                     if isinstance(data, dict) and data.get("type") == "additional_info":
#                         additional_info = data.get("data", {})
#                         yield ServerSentEvent(data=additional_info, event="additional_info")

#             if final_message_id and additional_info:
#                     # 将additional_info更新到state中
#                     await self.agent.aupdate_state(
#                         config,
#                         {"additional_info": {final_message_id: additional_info}}    
#                     )    

#          # 2.4.返回结束标识
#         yield ServerSentEvent(data="[DONE]", event="done")


import time
from datetime import datetime
from collections.abc import AsyncIterator
from langchain_core.messages import HumanMessage, AIMessage
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi.sse import ServerSentEvent

from src.plant_agent.modules.chat.models import ChatMessage
from src.plant_agent.modules.chat.schemas import ChatRequest
from src.plant_agent.modules.chat.exceptions import ChatThreadNotFoundError
from src.plant_agent.modules.chat.repository import ChatThreadRepository
from src.plant_agent.core.logging import get_logger

logger = get_logger(__name__)


class ChatService:
    def __init__(self, session: AsyncSession, agent):
        self.session = session
        self.repository = ChatThreadRepository(session)
        self.agent = agent

    async def chat_stream(self, user_id: int, request: ChatRequest) -> AsyncIterator[ServerSentEvent]:
        # 1. 校验会话归属
        thread = await self.repository.required_owner(user_id, request.thread_id)
        if thread is None:
            raise ChatThreadNotFoundError()

        started_at = time.perf_counter()

        # 2. 先插入用户消息（落库）
        user_msg = ChatMessage(
            session_id=thread.id,
            user_id=user_id,
            role="user",
            content=request.message,
            content_type="text",
        )
        self.session.add(user_msg)

        # 3. 插入一条空的 AI 消息占位，流结束后再补内容
        ai_msg = ChatMessage(
            session_id=thread.id,
            user_id=user_id,
            role="assistant",
            content="",
            content_type="text",
        )
        self.session.add(ai_msg)
        await self.session.flush()
        await self.session.commit()  # 先提交，保证消息 ID 生成

        # 4. 组织 Agent 输入
        _input = {
            "messages": [HumanMessage(content=request.message)],
            "session_id": thread.id,
            "user_id": user_id,
            "input_images": request.image_urls or [],
        }
        config = {"configurable": {"thread_id": str(request.thread_id)}}

        final_message_id = None
        additional_info = {}
        chunks: list[str] = []

        try:
            stream = await self.agent.astream_events(
                input=_input,
                config=config,
                version="v3",
            )

            async for event in stream:
                method = event['method']

                # 🚨 1. 过滤掉路由节点内部模型调用的所有事件
                if "intent_router" in (event.get("tags") or []):
                    continue

                #    2. 只接受最终回答节点产生的事件（按你图里的节点名/run name）
                #    generate / chitchat / handle_chitchat 是允许输出的
                node_name = (
                    event.get("metadata", {}).get("langgraph_node")
                    or event.get("name", "")
                )
                ALLOWED_NODES = {"generate", "chitchat", "handle_chitchat", "generate_node"}
                if node_name and node_name not in ALLOWED_NODES:
                    continue

                if method == 'messages':
                    data = event['params']['data'][0]
                    text = None
                    if isinstance(data, AIMessage):
                        text = data.text
                    elif isinstance(data, dict):
                        if data.get('delta') and data['delta'].get('text'):
                            text = data['delta'].get('text')
                        elif data.get('event') == 'message-start' and data.get('id'):
                            final_message_id = data.get('id')

                    if text:
                        chunks.append(text)
                        yield ServerSentEvent(data=text, event="message")

                if method == 'custom':
                    data = event["params"]["data"]
                    if isinstance(data, dict) and data.get("type") == "additional_info":
                        additional_info = data.get("data", {})
                        yield ServerSentEvent(data=additional_info, event="additional_info")

            if final_message_id and additional_info:
                await self.agent.aupdate_state(
                    config,
                    {"additional_info": {final_message_id: additional_info}},
                )

        except Exception as e:
            logger.error(f"Agent 流式失败: {e}", exc_info=True)
            ai_msg.is_error = True

        finally:
            # 5. 落库：无论成功失败，把最终回答写入占位 AI 消息
            answer = "".join(chunks) or "（模型未返回内容）"
            ai_msg.content = answer
            ai_msg.latency_ms = int((time.perf_counter() - started_at) * 1000)

            # 更新会话计数与最后时间
            thread.message_count += 2
            thread.last_message_at = datetime.now()

            await self.session.commit()

        # 6. 结束标识
        yield ServerSentEvent(data="[DONE]", event="done")