from datetime import datetime
from sqlalchemy import String,  Boolean, func, text , Index , ForeignKey ,  Integer , BigInteger , Text , JSON , SmallInteger , DateTime , CHAR , Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship
from src.plant_agent.common.models import Base , CreateAtMixin , UpdateAtMixin
from sqlalchemy.orm import backref


# chat_session 聊天会话表
class ChatSession(Base, CreateAtMixin , UpdateAtMixin):
    __tablename__ = "chat_sessions"
    __table_args__ = (
        Index("idx_sessions_user_time", "user_id", "status", "last_message_at"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "comment": "聊天会话表"},
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    session_uuid: Mapped[str] = mapped_column(CHAR(32), unique=True, nullable=False)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str | None] = mapped_column(String(100), nullable=True, default="新对话")
    session_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="chat", server_default="chat"
    )
    env_profile: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="环境画像")
    env_asked: Mapped[list | None] = mapped_column(JSON, nullable=True, comment="已追问字段")
    context_summary: Mapped[str | None] = mapped_column(Text, nullable=True, comment="滚动摘要")
    message_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    is_pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("0"))
    status: Mapped[int] = mapped_column("status",Integer, nullable=False, default=1, server_default=text("1"))

    user = relationship("User", back_populates="sessions")
    messages = relationship(
        "ChatMessage", back_populates="session",
        cascade="all, delete-orphan", order_by="ChatMessage.id"
    )

# chat_messages 聊天消息表  - 多轮对话的持久化事实，支撑"历史记录"与 Agent 上下文窗口。
class ChatMessage(Base, CreateAtMixin , UpdateAtMixin):
    __tablename__ = "chat_messages"
    __table_args__ = (
        Index("idx_messages_session_id", "session_id", "id"),
        Index("idx_messages_user_time", "user_id", "created_at"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "comment": "聊天消息表"},
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False, comment="user/assistant/system/tool")
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="text", server_default="text"
    )
    image_urls: Mapped[list | None] = mapped_column(JSON, nullable=True)
    intent: Mapped[str | None] = mapped_column(String(30), nullable=True)
    references_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    followup_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_error: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("0"))
    status: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default=text("1"))

    session = relationship("ChatSession", back_populates="messages")


# 诊断记录表
class DiagnosisRecord(Base, CreateAtMixin , UpdateAtMixin):
    __tablename__ = "diagnosis_records"
    __table_args__ = (
        Index("idx_diag_user_time", "user_id", "created_at"),
        Index("idx_diag_plant", "plant_id", "created_at"),
        Index("idx_diag_type", "diagnosis_type", "severity"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "comment": "诊断记录表"},
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    session_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    plant_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("plants.id", ondelete="SET NULL"), nullable=True
    )
    plant_name_raw: Mapped[str | None] = mapped_column(String(100), nullable=True)
    image_url: Mapped[str] = mapped_column(String(500), nullable=False)
    symptom_tags: Mapped[list | None] = mapped_column(JSON, nullable=True)
    diagnosis_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    severity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Numeric(3, 2), nullable=True)
    conclusion: Mapped[str | None] = mapped_column(Text, nullable=True)
    suggestions: Mapped[list | None] = mapped_column(JSON, nullable=True)
    raw_ai_response: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    feedback: Mapped[int | None] = mapped_column(SmallInteger, nullable=True, comment="1有帮助 -1不准")
    status: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default=text("1"))

    user = relationship("User", back_populates="diagnoses")
    plant = relationship("Plant")

