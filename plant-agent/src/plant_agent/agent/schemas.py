from typing import Literal, Any, Annotated
from langgraph.graph import MessagesState
from pydantic import BaseModel, Field

# 1. 定义意图常量（对应你流程图上的 4 个核心分支 + fallback 兜底）
Intent = Literal[
    "vision",       # 识图/诊断
    "retrieve",     # 养护问答
    "recommend",    # 植物推荐
    "chitchat",     # 闲聊
    "fallback",     # 兜底
]

# 2. 路由节点返回的结构化结果（供 intent_router.py 使用）
class RouteResult(BaseModel):
    """意图识别结果"""
    intent: Intent = Field(description="本轮消息应该进入的工作流")
    reason: str = Field(description="判断该意图的理由")

# 3. 自定义合并函数（保留黑马的优秀设计，用于把检索到的引用信息按消息ID合并）
AdditionalInfo = dict[str, Any]

def merge_additional_info( # 自定义状态合并机制 - 防止出现新值覆盖旧值
    left: dict[str, AdditionalInfo],# 表示state中已经存在的旧数据
    right: dict[str, AdditionalInfo],# 代表当前节点刚刚执行完新返回的数据
) -> dict[str, AdditionalInfo]:
    """按照AI消息id合并引用信息"""
    if not left:
        return right
    if not right: 
        return left
    return {**left, **right}

# 4. 植物 Agent 的核心 State 定义（继承自 MessagesState）
class PlantAgentState(MessagesState):
    """智能花卉 Agent 主图状态"""
    
    # --- 路由流转相关 ---
    previous_workflow: Intent    # 上轮对话激活的工作流
    active_workflow: Intent      # 本轮对话激活的工作流
    
    # --- 项目特有的输入数据 ---
    user_id: int | None = None
    session_id: int | None = None
    input_images: list[str] = [] # 用户本轮上传的图片 URL 列表
    env_profile: dict = {}       # 用户的环境画像（朝向、温度等）
    
    # --- 中间结果暂存区 ---
    vision_result: dict | None = None    # 视觉模型识别的结果
    retrieved_chunks: list[dict] = []    # RAG 检索到的文本切片
    recommended_plants: list[dict] = []  # 推荐出来的植物卡片数据
    
    # --- 特殊控制字段 ---
    chitchat_count: int = 0      # 闲聊计数器，存在 State 里
    answer: str = ""             # 最终生成的文本（供流式输出用）
    
    # --- 记录引用信息 ---
    additional_info: Annotated[
        dict[str, AdditionalInfo],
        merge_additional_info,
    ]