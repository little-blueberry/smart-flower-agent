from src.plant_agent.agent.schemas import PlantAgentState
from src.plant_agent.core.logging import get_logger

logger = get_logger(__name__)


class PersistAgent:
    def __init__(self):
        logger.info("Persist 节点初始化完成（方案 A：仅整理状态，落库交由 achat/service）✅️")

    async def persist(self, state: PlantAgentState) -> dict:
        logger.info("--- 进入 persist 节点（仅状态整理） ---")

        session_id = state.get("session_id")
        # 兼容所有分支：优先取 answer，没有就取最后一条消息
        answer = state.get("answer")
        messages = state.get("messages", [])
        if not answer and messages:
            last_msg = messages[-1]
            answer = last_msg.content if hasattr(last_msg, "content") else str(last_msg)

        chitchat_count = state.get("chitchat_count", 0)

        logger.info(
            f"【状态整理】Session: {session_id}, 闲聊次数: {chitchat_count}, "
            f"回复长度: {len(str(answer))}"
        )

        # 不写数据库。真正写 chat_messages 的时机在 achat/service.py 的 finally 块。
        return {}


def init_persist_agent() -> PersistAgent:
    return PersistAgent()