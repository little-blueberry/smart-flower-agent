from datetime import datetime
from sqlalchemy import String, DateTime, Boolean, func, text , BigInteger
from sqlalchemy.orm import Mapped, mapped_column, relationship
from src.plant_agent.common.models import Base , CreateAtMixin , UpdateAtMixin
"""
- 注册时 `username` 与 `email` 至少提供一个；本项目 MVP 以 `username` 必填。
- 密码强度：≥ 8 位， 含字母与数字（ Pydantic 校验，不落库）。
- 登录失败计数可选 (Redis) , 连续 5 次锁定 15 分钟。
"""
class User(Base, CreateAtMixin , UpdateAtMixin):
    __tablename__ = "users"
    __table_args__ = (
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "comment": "用户表"},
    )

    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True, comment="主键"
    )
    username: Mapped[str] = mapped_column(
        String(50), unique=True, nullable=False, comment="登录名"
    )
    email: Mapped[str | None] = mapped_column(
        String(120), unique=True, nullable=True, comment="邮箱"
    )
    phone: Mapped[str | None] = mapped_column(
        String(20), unique=True, nullable=True, comment="手机号"
    )
    hashed_password: Mapped[str] = mapped_column(
        String(255), nullable=False, comment="bcrypt 密码哈希"
    )
    nickname: Mapped[str | None] = mapped_column(String(50), nullable=True, comment="昵称")
    avatar_url: Mapped[str | None] = mapped_column(String(500), nullable=True, comment="头像")
    bio: Mapped[str | None] = mapped_column(String(200), nullable=True, comment="简介")
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1"), comment="是否启用"
    )
    is_superuser: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("0"), comment="是否管理员"
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[int] = mapped_column(
        "status", nullable=False, default=1, server_default=text("1"), comment="1正常 0注销"
    )


    sessions = relationship("ChatSession", back_populates="user", cascade="all, delete-orphan")
    diagnoses = relationship("DiagnosisRecord", back_populates="user")