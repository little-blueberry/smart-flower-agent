import base64
import json
import mimetypes
import time
import uuid
from collections.abc import AsyncIterator
from datetime import datetime

from fastapi import UploadFile
from langchain_core.messages import HumanMessage
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from src.plant_agent.core.config import settings
from src.plant_agent.core.exceptions import ExternalServiceError
from src.plant_agent.core.logging import get_logger
from src.plant_agent.modules.chat.exceptions import ChatThreadNotFoundError
from src.plant_agent.modules.chat.models import ChatMessage, ChatSession
from src.plant_agent.modules.chat.repository import ChatThreadRepository
from src.plant_agent.modules.upload.service import STATIC_DIR, UploadService
from .schemas import AgentChatData, AgentChatRequset, ChatUsage

logger = get_logger(__name__)

# ==================== 流式输出过滤 ====================
# 只有这些节点的大模型输出才允许作为正文推给前端；
# 意图识别、检索复杂度判定等中间节点也会产生 on_chat_model_stream 事件，必须屏蔽
_STREAM_ALLOWED_NODES = {"generate", "chitchat", "handle_chitchat", "generate_node"}
# 结构化路由结果的特征片段：命中即说明是中间产物，不是给用户看的正文
_ROUTER_NOISE_MARKERS = ("RouteResult(", "reason=", "active_workflow", '{"intent"')
# 内部判定用的模型调用标签：intent_router 意图识别、retrieve_internal 检索复杂度判定
_NOISE_TAGS = ("intent_router", "retrieve_internal")


def _is_noise_event(event: dict) -> bool:
    """判断 astream_events 事件是否为不应下发的中转节点输出"""
    # 1. 内部判定型模型调用打了 tags（intent_router / retrieve_internal），按 tag 直接排除
    tags = [str(tag) for tag in (event.get("tags") or [])]
    if any(key in tag for tag in tags for key in _NOISE_TAGS):
        return True

    # 2. 按节点名白名单过滤：retrieve 的问题复杂度判定同样会触发模型流式事件
    node = (event.get("metadata") or {}).get("langgraph_node")
    # metadata 缺失时不做节点过滤，交给下面的文本特征兜底，
    # 避免个别版本不写 langgraph_node 时把正常正文整条流误杀
    if node is not None and node not in _STREAM_ALLOWED_NODES:
        return True

    return False


def _looks_like_router_noise(text: str) -> bool:
    """文本兜底过滤：结构化结果可能被拆成多个 chunk，逐块拦截"""
    return any(marker in text for marker in _ROUTER_NOISE_MARKERS)


class AgentChatService:
    """Agent 对话业务：会话校验 → 消息落库 → 调图 → 回写结果。

    注意：这里的 agent 是 lifespan 中构建好的 CompiledStateGraph，
    会话记忆由 checkpointer 负责（thread_id 用 ChatSession.session_uuid）。
    """

    def __init__(self, session: AsyncSession, agent: CompiledStateGraph) -> None:
        self.session = session
        self.agent = agent
        self.repository = ChatThreadRepository(session)

    # ==================== 非流式 ====================

    async def chat(
        self,
        request: AgentChatRequset,
        user_id: int,
        files: list[UploadFile] | None = None,  # 图片文件会通过 HTTP 请求（通常是 multipart/form-data 格式）传给后端。FastAPI 用 UploadFile 这个对象来接住这个文件
    ) -> AgentChatData:
        """一次性返回完整回答（stream=false）"""
        started_at = time.perf_counter()

        # 1. multipart 场景：先把上传的图片存盘，换成可访问的 URL (前端 -> 后端)
        image_urls = list(request.image_urls)
        for file in files or []:
            uploaded = await UploadService.save_image(file, scene="chat")
            image_urls.append(uploaded.url)

        # 2. 找到会话；没传 session_id 则自动新建
        thread = await self._get_or_create_thread(
            request.session_id, user_id, request.text
        )

        # 3. 先记录下用户消息，保证即使模型调用失败，历史里也能看到用户问了什么
        await self.repository.add_message(
            ChatMessage(
                session_id=thread.id,
                user_id=user_id,
                role="user",
                content=request.text,
                content_type=self._content_type(request.text, image_urls),
                image_urls=image_urls or None,
            )
        )
        self._touch_thread(thread, request.text)
        await self.session.commit()

        # 4. 调用 Agent（thread_id 与 checkpointer 的键一致，才能续上多轮记忆）
        config = {"configurable": {"thread_id": thread.session_uuid}}
        try:
            result = await self.agent.ainvoke(
                {
                    # 文字只放 messages；图片单独放 input_images，
                    # 否则 intent_router 拿不到图片、也无法从多模态 content 中取到文本
                    "messages": [HumanMessage(content=request.text or "")],
                    "input_images": list(image_urls),
                    "session_id": thread.id,
                    "user_id": user_id,
                },
                config=config,
            )
        except Exception as exc:  # noqa: BLE001 - 模型侧异常统一转成 502，避免把堆栈暴露给前端
            logger.error(f"Agent 对话失败: {exc}", exc_info=True)
            raise ExternalServiceError("模型服务暂时不可用，请稍后重试") from exc

        #  从模型返回的content中只提取出纯文本
        ai_message = result["messages"][-1]
        answer = self._extract_text(ai_message.content)
        # getattr(对象, "属性名的字符串", 默认值)
        # 去 对象 里面找有没有叫 "属性名" 的东西 - 如果找到了，就把它的值返回。如果没找到，不要报错 返回你指定的 默认值。
        usage = getattr(ai_message, "usage_metadata", None) or {} # ai_message 对象里有一个 usage_metadata 属性，用来记录这次对话消耗了多少 Token

        # 5. 落助手消息并更新会话统计
        latency_ms = int((time.perf_counter() - started_at) * 1000)
        assistant_message = ChatMessage(
            session_id=thread.id,
            user_id=user_id,
            role="assistant",
            content=answer,
            content_type="text",
            model_name=settings.llm.chat_model,
            prompt_tokens=usage.get("input_tokens"),
            completion_tokens=usage.get("output_tokens"),
            latency_ms=latency_ms,
        )
        await self.repository.add_message(assistant_message)
        thread.message_count += 1
        thread.last_message_at = datetime.now()
        await self.session.commit()

        return AgentChatData(
            session_id=thread.id,
            session_uuid=thread.session_uuid,
            message_id=assistant_message.id,
            answer=answer,
            model_name=settings.llm.chat_model,
            usage=ChatUsage(
                prompt_tokens=assistant_message.prompt_tokens or 0,
                completion_tokens=assistant_message.completion_tokens or 0,
            ),
            latency_ms=latency_ms, # 耗时（毫秒）
        )

    # ==================== 流式 ====================

    async def chat_stream(
        self,
        request: AgentChatRequset,
        user_id: int,
        files: list[UploadFile] | None = None,
    ) -> AsyncIterator[str]:
        """以 SSE 形式逐 token 返回（stream=true，前端默认走这里）"""
        started_at = time.perf_counter() # 目前性能测试和代码计时最推荐、最精确的方法 像是一个“高精度秒表”，专门用来测量一段代码到底运行了多久

        # 1. 图片存盘
        image_urls = list(request.image_urls)
        for file in files or []:
            # UploadService.save_image 会把这个文件真正存进服务器的硬盘（或云存储）
            # 然后返回一个类似 /static/uploads/2026/xx/xxx.jpg 的网址（URL）
            uploaded = await UploadService.save_image(file, scene="chat")
            image_urls.append(uploaded.url)

        # 2. 会话与用户消息
        thread = await self._get_or_create_thread(
            request.session_id, user_id, request.text
        )
        await self.repository.add_message(
            ChatMessage(
                session_id=thread.id,
                user_id=user_id,
                role="user",
                content=request.text,
                content_type=self._content_type(request.text, image_urls),
                image_urls=image_urls or None,
            )
        )

        # 3. 先插入一条空的助手消息占位：
        #    这样首帧就能把 message_id 返回给前端，且客户端中途断开也会留下记录
        # 是因为没有这个空壳的话用户直接发消息，前端就拿不到message_id就不能边输出边展示了
        # 先建一个空壳（占位） -> 拿到身份证（message_id） -> 边生成边推给前端 -> 最后把空壳填满。这是构建高可用、高容错 Agent 系统的必经之路
        assistant_message = ChatMessage(
            session_id=thread.id,
            user_id=user_id,
            role="assistant",
            content="",
            content_type="text",
            model_name=settings.llm.chat_model,
        )
        await self.repository.add_message(assistant_message)
        self._touch_thread(thread, request.text)
        thread.message_count += 1  # 占位的助手消息也要计入总数
        await self.session.commit()

        import json
        from fastapi.sse import ServerSentEvent
        """
        ServerSentEvent 就是把这些商品打包成符合 SSE协议 的标准格式，
        然后通过 HTTP 长连接源源不断地推给前端

        通过指定 event="xxx" 参数，可以给不同的数据打上“标签”：
            event="meta"：告诉前端“这是首帧握手数据，请拿好 message_id”36。
            event="token"：告诉前端“这是大模型吐出的正文，请追加到屏幕上”。
            event="done"：告诉前端“生成完毕，可以关闭加载动画了”。
            event="error"：告诉前端“系统出错了，请弹出错误提示”。
        """

        # 4. 首帧 meta：告知前端本次会话与消息 ID
        yield ServerSentEvent(
            event="meta",
            data=json.dumps({
                "session_id": thread.id,
                "session_uuid": thread.session_uuid,
                "message_id": assistant_message.id,
            }, ensure_ascii=False)
        )

        chunks: list[str] = []
        usage: dict = {}

        try:
            config = {"configurable": {"thread_id": thread.session_uuid}}

            # 图片必须通过 input_images 进入 state：intent_router 依赖它强制走 vision，
            # vision 节点也从这个字段取图；消息 content 只放文字，避免取文本时拿到 list
            graph_input = {
                "messages": [HumanMessage(content=request.text or "")],
                "input_images": list(image_urls),
                "session_id": thread.id,
                "user_id": user_id,
            }

            stream = self.agent.astream_events(
                input=graph_input,
                config=config,
                version="v2"
            )

            # 原来v3的代码形式
            # async for message in stream.messages:
            #     async for piece in message.text:
            #         if piece:
            #             chunks.append(piece)
            #             yield ServerSentEvent(
            #                 event="token",
            #                 data=json.dumps({"t": piece}, ensure_ascii=False)
            #             )
                        
            #     # token_usage = await message.usage
            #     # if token_usage:
            #     #     usage = token_usage

            # yield ServerSentEvent(
            #     event="done",
            #     data=json.dumps({"message_id": assistant_message.id, "usage": usage}, ensure_ascii=False)
            # )

            # 改用v2
            # 直接遍历 event，从中提取数据
            async for event in stream:
                # 我们只关心大模型吐字的事件 (event="on_chat_model_stream")
                if event["event"] != "on_chat_model_stream":
                    continue

                # 过滤掉意图识别、检索判定等节点产生的事件，防止 RouteResult/reason 泄漏到正文
                if _is_noise_event(event):
                    continue

                chunk = event["data"]["chunk"]
                # chunk.content 可能是 str，也可能是多模态 block 列表，统一抽成纯文本
                piece = self._extract_text(chunk.content)
                if not piece or _looks_like_router_noise(piece):
                    continue

                chunks.append(piece)
                yield ServerSentEvent(
                    event="token",
                    data=json.dumps({"t": piece}, ensure_ascii=False)
                )

                if getattr(chunk, "usage_metadata", None):
                    usage = chunk.usage_metadata

        except Exception as exc:
            logger.error(f"Agent 流式对话失败: {exc}", exc_info=True)
            yield ServerSentEvent(
                event="error",
                data=json.dumps({"code": 50201, "message": "模型服务暂时不可用，请稍后重试"}, ensure_ascii=False)
            )
            return
        
        latency_ms = int((time.perf_counter() - started_at) * 1000)
        # 5. 流结束后，把完整回答补写进刚才那条占位消息
        assistant_message.content = "".join(chunks) or "（模型未返回内容）"
        assistant_message.prompt_tokens = usage.get("input_tokens")
        assistant_message.completion_tokens = usage.get("output_tokens")
        assistant_message.latency_ms = latency_ms
        thread.last_message_at = datetime.now()
        await self.session.commit()

        yield ServerSentEvent(
                event="done",
                data=json.dumps({
                    "message_id": assistant_message.id, 
                    "usage": usage,
                    "latency_ms": latency_ms  # 将耗时一并发送
                }, ensure_ascii=False)
        )

    # ==================== 会话处理 ====================

    # 找聊天框
    async def _get_or_create_thread(
        self, session_id: int | None, user_id: int, text: str | None
    ) -> ChatSession:
        """取会话；没传 ID 则新建一个（标题取用户第一句话）"""
        # 1. 传了 ID：必须存在且属于当前用户，否则抛业务异常
        if session_id is not None:
            thread = await self.repository.get_thread(session_id, user_id)
            if thread is None:
                raise ChatThreadNotFoundError()
            return thread

        # 2. 没传 ID 的话：就自动建会话，session_uuid 同时用作 checkpointer 的 thread_id
        thread = ChatSession(
            user_id=user_id,
            session_uuid=uuid.uuid4().hex, # 把生成的 session_uuid 当做 LangGraph 的 thread_id，这样Checkpointer就和数据库同步
            title=self._make_title(text),
            session_type="chat",
            message_count=0,
            last_message_at=datetime.now(),
        )
        await self.repository.add(thread)
        await self.session.flush()  # 拿到自增主键，后续消息需要 session_id
        return thread
 
    # 更新记录
    def _touch_thread(self, thread: ChatSession, text: str | None) -> None:
        """更新会话的最后消息时间、消息数，并在首轮对话时补标题"""
        thread.message_count = (thread.message_count or 0) + 1
        thread.last_message_at = datetime.now()

        # 只有标题还是默认值时才用用户输入覆盖，避免把用户手动改的标题冲掉
        if thread.title in (None, "", "新对话") and text and text.strip():
            thread.title = text.strip()[:20]

    # 起名字
    @staticmethod
    def _make_title(text: str | None) -> str:
        """新建会话时的标题：取用户输入前 20 字，纯图片则用固定文案"""
        if text and text.strip(): # 如果text不是 None 也不是纯空格
            return text.strip()[:20]
        return "图片咨询"

    # ==================== 消息组装 ====================

    # 判断消息类型
    @staticmethod
    def _content_type(text: str | None, image_urls: list[str]) -> str:
        """标记消息类型，方便前端决定用哪种气泡渲染"""
        if image_urls and text:
            return "mixed"
        if image_urls:
            return "image"
        return "text"

    #  组装为大模型认的格式  如果是mixed 就拼接为 拼接成 [{"type": "text", ...}, {"type": "image_url", ...}]
    @staticmethod
    def _build_content(text: str | None, image_urls: list[str]):
        """
        “多模态”模型(比如通义千问 VL) , API 协议要求把“文字”和“图片”打包成一个列表发过去

        把文字与图片组装成模型可识别的多模态  content  类似于这种形态
        [
            {"type": "text", "text": "这植物怎么了？"},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,..."}}
        ]
        
        """
        # 纯文本：直接传字符串，兼容性最好
        if not image_urls:
            return text or ""

        # 图文混合：按 OpenAI 兼容协议组装 content blocks
        blocks: list[dict] = []
        if text:
            blocks.append({"type": "text", "text": text})
        for url in image_urls:
            blocks.append(
                {"type": "image_url", "image_url": {"url": _to_model_image_url(url)}}
            )
        return blocks

    # 提取纯文本
    @staticmethod
    def _extract_text(content) -> str:
        """
        大模型返回的数据有时候是字符串，有时候是一个复杂的列表（里面包含文本块、状态块等）。
        这个方法负责把这些杂乱的返回结果“拍平” , 从模型返回的content中只提取出纯文本
        """
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            # 如果从content中取出的一个block时字典并且类型是text和text_delta类型的就取出block中的text对应的内容并利用join拼接
            return "".join(
                block.get("text", "")
                for block in content
                if isinstance(block, dict) and block.get("type") in ("text", "text_delta")
            )
        return ""


    # 直接使用 ServerSentEvent 代替
    # 流式输出的信封 
    # @staticmethod
    # def _sse(event: str, data: dict) -> str:
    #     """
    #     按 SSE 规范拼报文：event + data 两个字段，块之间空行分隔
    #     前端接收的格式：
    #         event: status
    #         data: {"message": "正在分析植物图片..."}
    #     """
    #     return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

# 图片转 Base64 (后端 -> 大模型)
def _to_model_image_url(url: str) -> str:
    """把本地 /static 图片转成 base64 data URI。

    模型服务在公网，访问不到本机的相对路径，所以本地图片必须先内联成 base64。
    转成一长串 data:image/jpeg;base64,... 的字符，大模型直接解析这串字符就能看到图片。
    """
    # startswith 它专门用来检查一个字符串的开头是不是指定的内容。如果是，返回 True；如果不是，返回 False
    if url.startswith(("http://", "https://", "data:")):
        return url

    # 拼接本地绝对路径
    path = STATIC_DIR / url.removeprefix("/static/")
    if not path.exists():
        return url

    # 告诉大模型这是一张什么格式的图片
    mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
    # 读取二进制 -> Base64 编码 -> 解码为 UTF-8 字符串
    encoded = base64.b64encode(path.read_bytes()).decode()
    # 拼装成 Data URI 格式返回
    return f"data:{mime};base64,{encoded}"
