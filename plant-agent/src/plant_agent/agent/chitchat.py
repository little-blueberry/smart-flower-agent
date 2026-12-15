# 将原来的 plant_advisor 改为 chitchat
from typing import NotRequired
from langchain.chat_models import init_chat_model
from langchain_core.messages import AIMessage, SystemMessage
from langgraph.graph import StateGraph
from langchain_openai import ChatOpenAI 

from src.plant_agent.agent.schemas import PlantAgentState # 导入你刚才定义的主 State
from src.plant_agent.core.config import settings
from src.plant_agent.core.logging import get_logger

logger = get_logger(__name__)

# 1. 专属闲聊的人设 Prompt
SYSTEM_MESSAGE = """
你是“智慧养殖”的植物百科闲聊助手。
要求：
1. 回复友好、自然，最多两句话。
2. 每次回复都要自然引导用户回到植物养护、种植推荐等话题。
3. 如果用户问非植物相关的高风险问题（如医疗、法律），请礼貌拒绝。
""".strip()

MAX_CHITCHAT_COUNT = 3


class ChitchatAgent:
    def __init__(self) -> None:
        # 初始化大模型
        self.model = ChatOpenAI(
            model=settings.llm.chat_model,
            base_url=settings.llm.base_url,
            api_key=settings.llm.api_key,
            extra_body={"thinking": {"type": "disabled"}},
        )

    async def handle_chitchat(self, state: PlantAgentState) -> dict:
        """处理闲聊逻辑"""

        count = state.get("chitchat_count", 0)
        logger.info(
            f"[chitchat] 进入: count={count}, "
            f"previous_workflow={state.get('previous_workflow')}, "
            f"active_workflow={state.get('active_workflow')}"
        )

        # 【核心逻辑】如果上轮不是闲聊（说明用户刚切过来），计数清零
        if state.get("previous_workflow") != "chitchat":
            count = 0

        # 如果超过 3 次，强行终止闲聊，返回固定话术
        if count >= MAX_CHITCHAT_COUNT:
            return {
                "messages": [
                    AIMessage("我们聊得有些跑题啦。我是您的植物管家，您家里的绿植最近有遇到什么养护问题吗？")
                ],
                "active_workflow": "chitchat",
            }

        # 🚨 过滤历史消息中混入的结构化路由污染（RouteResult/reason 会被模型复述）
        clean_messages = []
        for m in state["messages"]:
            content = m.content if isinstance(m.content, str) else ""
            if (
                "RouteResult(" in content
                or "reason=" in content
                or "active_workflow" in content
                or '{"intent"' in content
            ):
                continue
            clean_messages.append(m)

        # 正常调用大模型闲聊（必须用清洗后的历史，否则模型会照着念 reason）
        response = await self.model.ainvoke(
            [SystemMessage(content=SYSTEM_MESSAGE), *clean_messages]
        )
        
        return {
            "messages": [response],
            "chitchat_count": count + 1,
            "active_workflow": "chitchat",
        }

    def build(self):
        """构建子图"""
        builder = StateGraph(PlantAgentState)
        builder.add_node("handle_chitchat", self.handle_chitchat)
        builder.set_entry_point("handle_chitchat")
        builder.set_finish_point("handle_chitchat")

        # 注意：compile(checkpointer=True) 表示使用主图传下来的 Checkpointer
        return builder.compile(checkpointer=True)

def init_chitchat_agent():
    return ChitchatAgent().build()