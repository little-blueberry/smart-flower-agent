from pydantic import BaseModel, Field, model_validator


class AgentChatRequset(BaseModel):
    """Agent 对话请求。

    JSON 入参直接用这个模型校验；multipart 入参会在路由层先转成同样的结构，
    保证下游 service 只处理一种数据形态。
    """

    session_id: int | None = Field(default=None, description="会话 ID，不传则自动新建会话")
    text: str | None = Field(default=None, max_length=2000, description="用户文本，最多 2000 字")
    image_urls: list[str] = Field(
        default_factory=list, max_length=2, description="图片地址，最多 2 张"
    )
    stream: bool = Field(default=True, description="是否流式返回，默认 true")

    @model_validator(mode="after")
    def check_content(self):
        # 纯图片或纯文字都允许，但不能两个都为空
        if not (self.text and self.text.strip()) and not self.image_urls:
            raise ValueError("text 与 image_urls 至少提供一个")
        return self


class ChatUsage(BaseModel):
    """本次对话的 token 用量"""

    prompt_tokens: int = 0
    completion_tokens: int = 0


class AgentChatData(BaseModel):
    """非流式对话响应（流式走 SSE，不用这个结构）"""

    session_id: int
    session_uuid: str
    message_id: int = Field(..., description="助手消息 ID，可用于后续反馈或定位")
    answer: str
    model_name: str | None = None
    usage: ChatUsage = Field(default_factory=ChatUsage)
    latency_ms: int = 0  # 耗时 延迟，单位毫秒
