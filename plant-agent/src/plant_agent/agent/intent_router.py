import re
from typing import Literal
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from src.plant_agent.agent.schemas import PlantAgentState
from src.plant_agent.core.config import settings
from src.plant_agent.core.logging import get_logger

logger = get_logger(__name__)

# ==========================================
# 1. 定义路由结构
# ==========================================
# 意图字面量，与主图的节点名称严格对应
Intent = Literal["vision", "retrieve", "recommend", "chitchat", "fallback"]

class RouteResult(BaseModel):
    """大模型返回的结构化意图结果"""
    intent: Intent = Field(description="本轮消息应该进入的工作流")
    reason: str = Field(description="判断该意图的理由")

# ==========================================
# 2. 规则匹配（寒暄类）
# ==========================================
SocialIntent = Literal["greeting", "thanks", "goodbye"]

# 匹配规则 (正则)
SOCIAL_PATTERNS = {
    "greeting": (r"(你|您)?好(呀|啊|哦)?", r"嗨", r"哈喽", r"hello", r"hi", r"在吗"),
    "thanks": (r"谢谢(你|您)?", r"多谢(你|您)?", r"感谢(你|您)?", r"辛苦了"),
    "goodbye": (r"再见", r"拜拜", r"先这样", r"没事了"),
}

# 固定回复 (这些回复将直接作为 AI 消息返回，不浪费大模型算力)
SOCIAL_RESPONSES = {
    "greeting": "您好，我是您的智能植物管家，可以帮您识别植物、提供养护建议或推荐适合的绿植。",
    "thanks": "不客气，祝您的植物越长越好！有问题随时问我。",
    "goodbye": "好的，期待下次为您解答植物养护问题。",
}

def normalize_message(message: str) -> str:
    """格式化消息，去掉空格和标点，方便正则匹配"""
    return re.sub(r"[\s，。！？、,.!?~～]", "", message).lower()

def match_social_intent(message: str) -> SocialIntent | None:
    """基于规则匹配寒暄意图"""
    normalized = normalize_message(message)
    for intent, patterns in SOCIAL_PATTERNS.items():
        if any(re.fullmatch(pattern, normalized) for pattern in patterns):
            return intent
    return None

# ==========================================
# 3. 大模型意图识别类
# ==========================================
SYSTEM_PROMPT = """
你是智能家养花卉助手的意图识别节点。请判断用户消息应该交给哪个工作流。

intent只能从以下选项中选择：
- vision：用户询问植物病害、要求诊断或可能上传了图片。
- retrieve：用户询问植物的养护方法、浇水、施肥、光照、换盆等专业养护知识。
- recommend：用户寻求植物推荐，如“推荐好养的植物”、“适合卧室的植物”、“家里有猫养什么”。
- chitchat：与植物专业无关的普通闲聊、问候、情感倾诉。
- fallback：无法判断用户意图。

请严格输出 JSON 格式，包含 intent 和 reason。
""".strip()

class IntentRouter:
    def __init__(self) -> None:
        # 初始化带有结构化输出的模型
        model = ChatOpenAI(
            model=settings.llm.chat_model,
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
            api_key=settings.llm.api_key,
            extra_body={"thinking": {"type": "disabled"}},
        )
        self.model = model.with_structured_output(RouteResult)

    async def route(self, state: PlantAgentState) -> dict:
        """
        核心路由函数：接收 State，返回需要更新的状态
        """
        # 1. 提取基础信息
        messages = state.get("messages", [])
        input_images = state.get("input_images", [])
        previous_workflow = state.get("previous_workflow", "fallback")
        
        if not messages:
            return {"active_workflow": "direct_reply"}

        current_message = messages[-1]
        # 兼容 LangChain 的 content 可能是 list（多模态 block）或 str
        if isinstance(current_message.content, str):
            text = current_message.content
        elif isinstance(current_message.content, list):
            text = "".join(
                block.get("text", "")
                for block in current_message.content
                if isinstance(block, dict) and block.get("type") == "text"
            )
        else:
            text = ""

        # 2. 拦截器：如果携带了图片，直接强制走 vision 分支（不依赖文字是否为空）
        if input_images:
            logger.info("检测到图片，强制路由至 vision 节点")
            return {"active_workflow": "vision"}

        # 3. 规则匹配：简单寒暄直接返回
        social_intent = match_social_intent(text)
        if social_intent:
            logger.info(f"匹配到规则寒暄: {social_intent}")
            # 直接把固定回复推入 messages，并标记意图
            from langchain_core.messages import AIMessage
            return {
                "messages": [AIMessage(content=SOCIAL_RESPONSES[social_intent])],
                "active_workflow": "chitchat" # 寒暄也算闲聊，避免大模型介入
            }

        # 4. 大模型意图识别
        # 拼接上下文（上一轮的工作流）
        context = f"上轮对话工作流: {previous_workflow}"
        
        try:
            result: RouteResult = await self.model.ainvoke(
                [
                    SystemMessage(content=SYSTEM_PROMPT),
                    HumanMessage(content=f"历史背景：{context}\n用户本轮消息：{text}\n"),
                ],
                config={"tags": ["intent_router"]},
            )
            intent_value = str(result.intent)  # 强制转成纯字符串
            logger.info(f"模型意图识别完成: intent={result.intent}, reason={result.reason}")
            return {"active_workflow": intent_value}
            
        except Exception as e:
            logger.exception("模型意图识别失败")
            # 异常兜底
            return {"active_workflow": "fallback"}


# ==========================================
# 4. 供主图调用的路由分发函数
# ==========================================
# 我们使用一个单例实例
_router_instance = IntentRouter()

async def intent_router_node(state: PlantAgentState) -> dict:
    """供 LangGraph 主图调用的异步节点函数"""
    return await _router_instance.route(state)

def route_condition(state: PlantAgentState) -> str:
    """
    条件边函数：读取 state 中的 active_workflow，返回下一个节点的名称
    """
    # 如果寒暄规则直接生成了回复，我们让它走向 "persist" 或 "generate"（取决于你的图连法）
    # 为了兼容之前的图，如果 active_workflow 是 chitchat，导向 chitchat 节点
    return state.get("active_workflow", "fallback")