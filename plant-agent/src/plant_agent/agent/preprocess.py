from langchain_core.messages import HumanMessage
from src.plant_agent.agent.schemas import PlantAgentState
from src.plant_agent.core.logging import get_logger

logger = get_logger(__name__)

async def preprocess_node(state: PlantAgentState) -> dict:
    """
    预处理节点：
    1. 提取并清洗本轮用户输入
    2. 初始化/更新路由流转相关的状态 (previous_workflow, active_workflow)
    3. 提取前端传来的图片和用户环境画像
    """
    logger.info("--- 进入 preprocess 节点 ---")

    # 1. 获取最新的用户消息（通常是 state["messages"] 列表里的最后一条）
    # 注意：LangGraph 的 MessagesState 底层使用 add_messages，消息会不断累积
    messages = state.get("messages", [])
    if not messages:
        logger.warning("State 中没有 messages！")
        # 即使没有消息，也要把本轮图片原样带下去，避免 vision 分支丢图
        return {"input_images": state.get("input_images") or []}

    # 取最后一条作为本轮输入（假设最后一条一定是 user 发的）
    current_message = messages[-1]
    
    # 2. 处理工作流状态流转
    # 上一轮的 active_workflow 变成了这一轮的 previous_workflow
    # 本轮开始前，把 active_workflow 清空
    previous_workflow = state.get("active_workflow", "fallback")
    
    # 3. 处理环境画像与图片
    # 如果前端在请求里传了新的图片和环境信息，这里要把它们取出来放到 state 顶层
    # （这部分数据通常是在调用 graph.ainvoke 时，通过 initial_state 传进来的）
    input_images = state.get("input_images") or []
    env_profile = state.get("env_profile", {})
    
    # 如果没有传环境画像，给个空字典防报错
    if not env_profile:
        env_profile = {}
        
    # 4. 如果历史记录里没有 chitchat_count，给个默认值 0 (虽然 State 里定义了默认，但这里再兜底一次)
    chitchat_count = state.get("chitchat_count", 0)

    # 5. 返回需要更新的字段
    return {
        "previous_workflow": previous_workflow,
        "active_workflow": "",  # 重置为本轮待定
        "input_images": input_images,
        "env_profile": env_profile,
        "chitchat_count": chitchat_count,
    }