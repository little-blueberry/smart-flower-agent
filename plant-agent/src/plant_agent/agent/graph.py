from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.types import Command
from langchain_openai import ChatOpenAI
from langchain_core.messages import AIMessage, SystemMessage, HumanMessage

from src.plant_agent.agent.schemas import PlantAgentState, Intent
from src.plant_agent.agent.chitchat import init_chitchat_agent
from src.plant_agent.agent.vision import init_vision_agent
from src.plant_agent.agent.retrieve import init_retrieve_agent
from src.plant_agent.agent.recommend import init_recommend_agent
from src.plant_agent.agent.persist import init_persist_agent
from src.plant_agent.agent.intent_router import route_condition , intent_router_node
from src.plant_agent.agent.preprocess import preprocess_node
from src.plant_agent.agent.persist import PersistAgent 

# ... 导入其他组件

from src.plant_agent.core.config import settings

# ==========================================
# 1. 把原来的 generate.py 的核心逻辑内联到这里
# ==========================================

def _is_polluted_message(message) -> bool:
    """判断历史消息是否被结构化路由结果污染，避免模型在正文里复述 reason"""
    content = getattr(message, "content", "")
    if not isinstance(content, str):
        return False
    return (
        "RouteResult(" in content
        or "reason=" in content
        or "active_workflow" in content
        or '{"intent"' in content
    )


def _format_vision(vision: dict) -> str:
    """把识图结果整理成背景资料段落，包含形态特点与关键习性"""
    lines = [
        f"识别植物：{vision.get('plant_name') or '未知'}",
        f"健康状态：{vision.get('health_status') or '未知'}",
    ]
    if vision.get("category"):
        lines.append(f"分类：{vision['category']}")
    if vision.get("latin_name"):
        lines.append(f"拉丁学名：{vision['latin_name']}")
    if vision.get("is_indoor") is not None:
        lines.append(f"适合家养：{'是' if vision['is_indoor'] else '否'}")
    if vision.get("features"):
        lines.append(f"形态特点：{vision['features']}")
    for key, label in (("light", "光照"), ("water", "水分"), ("temperature", "温度")):
        if vision.get(key):
            lines.append(f"{label}：{vision[key]}")
    return "识图结果：\n" + "\n".join(lines)


async def generate_node(state: PlantAgentState) -> dict:
    messages = state.get("messages", [])
    # 拼 Prompt 前先剔除被污染的历史消息
    messages = [m for m in messages if not _is_polluted_message(m)]
    retrieved = state.get("retrieved_chunks", []) or []
    vision = state.get("vision_result", {}) or {}
    recommends = state.get("recommended_plants", []) or []

    MAX_CONTEXT_CHARS = 3000
    MAX_RETRIEVED = 4
    MAX_RECOMMEND = 3
    parts = []

    if vision:
        parts.append(_format_vision(vision))

    if retrieved:
        lines = []
        total = 0
        for c in retrieved[:MAX_RETRIEVED]:
            content = (c.get("content") or "").strip()
            if not content:
                continue
            if total + len(content) > MAX_CONTEXT_CHARS:
                content = content[:max(0, MAX_CONTEXT_CHARS - total)]
            lines.append(f"- {content}")
            total += len(content)
            if total >= MAX_CONTEXT_CHARS:
                break
        if lines:
            parts.append("参考资料：\n" + "\n".join(lines))

    if recommends:
        lines = []
        for p in recommends[:MAX_RECOMMEND]:
            lines.append(f"- {p.get('name')}：{(p.get('summary') or '')[:120]}")
        if lines:
            parts.append("推荐列表：\n" + "\n".join(lines))

    context_str = "\n\n".join(parts) if parts else "暂无额外资料。"
    if len(context_str) > MAX_CONTEXT_CHARS:
        context_str = context_str[:MAX_CONTEXT_CHARS]

    last = messages[-1].content if messages else ""
    user_text = last if isinstance(last, str) else str(last)
    if len(user_text) > 2000:
        user_text = user_text[:2000]

    llm = ChatOpenAI(
        model=settings.llm.chat_model,
        api_key=settings.llm.api_key,
        base_url=settings.llm.base_url,
    )
    response = await llm.ainvoke(
        [
            SystemMessage(
                content=(
                     "你是智慧养殖的植物专家。只根据用户问题和背景资料回答，不要复述元数据。"
                    "凡是温度、光照、浇水频率、毒性等数值或结论，必须与背景资料中的原文完全一致，"
                    "禁止做近似、合并或改写。若背景资料中没有明确写，请回答“资料未明确说明”，不要自行编造。"
                )
            ),
            HumanMessage(content=f"用户问题：{user_text}\n\n背景资料：\n{context_str}"),
        ]
    )

    return {"answer": response.content, "messages": [response]}
# ==========================================
# 2. 主图构建函数 (也就是你发我的 orchestrator)
# ==========================================
def init_plant_graph(checkpointer: BaseCheckpointSaver, pdf_vs, structured_vs):
    """初始化植物主Graph"""
    builder = StateGraph(PlantAgentState)
    
    # 1. 先实例化各个 Agent
    chitchat_app = init_chitchat_agent()          # 编译好的子图，可以直接挂
    vision_agent = init_vision_agent()            # 普通类实例
    retrieve_agent = init_retrieve_agent(pdf_vs, structured_vs)
    recommend_agent = init_recommend_agent()
    persist_agent = init_persist_agent()

    # 2. 挂载节点：类实例必须传它的“方法”，不能传对象本身！
    builder.add_node("preprocess", preprocess_node)
    builder.add_node("intent_router", intent_router_node)
    builder.add_node("chitchat", chitchat_app)
    builder.add_node("vision", vision_agent.analyze_image)   #  挂方法
    builder.add_node("retrieve", retrieve_agent.retrieve)     #  挂方法
    builder.add_node("recommend", recommend_agent.recommend)  #  挂方法
    builder.add_node("generate", generate_node)
    builder.add_node("persist", persist_agent.persist)        #  挂方法

    # 连边（保持不变）
    builder.add_edge(START, "preprocess")
    builder.add_edge("preprocess", "intent_router")
    
    builder.add_conditional_edges(
        "intent_router",
        route_condition,
        {
            "vision": "vision",
            "retrieve": "retrieve",
            "recommend": "recommend",
            "chitchat": "chitchat",
            "direct_reply": "persist",
            "fallback": "generate"
        }
    )
    
    builder.add_edge("vision", "retrieve")
    builder.add_edge("retrieve", "generate")
    builder.add_edge("recommend", "generate")
    builder.add_edge("chitchat", "persist")
    builder.add_edge("generate", "persist")
    builder.add_edge("persist", END)

    return builder.compile(checkpointer=checkpointer)