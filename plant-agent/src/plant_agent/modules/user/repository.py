from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, select
from src.plant_agent.modules.chat.models import ChatSession, DiagnosisRecord
from .models import User

class UserRepository:

    # @staticmethod 是 Python 里的一个装饰器，意思是把这个方法声明为“静态方法”
    # 没有加该注释：创建实例后调用方法
    # repo = UserRepository()          repo.get_user(db)

    # 加了注释后：不需要创建实例，直接用 类名.方法名() 调用
    # await UserRepository.get_by_username(db, "green_thumb")
    @staticmethod
    async def get_by_username(db: AsyncSession, username: str) -> User | None:
        """根据用户名查询用户"""
        result = await db.execute(select(User).where(User.username == username))
        return result.scalar_one_or_none()

    @staticmethod
    async def create_user(db: AsyncSession, user: User) -> User:
        """创建新用户"""
        db.add(user)
        await db.commit()
        await db.refresh(user) # 刷新获取数据库生成的ID和时间
        return user

    @staticmethod
    async def get_by_id(db: AsyncSession, user_id: int) -> User | None:
        """按主键查询用户（鉴权依赖会频繁调用）"""
        result = await db.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    @staticmethod
    async def get_by_account(db: AsyncSession, account: str) -> User | None:
        """登录用：账号既可能是用户名，也可能是邮箱，一次查询同时匹配两者"""
        result = await db.execute(
            select(User).where((User.username == account) | (User.email == account))
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def get_by_email(db: AsyncSession, email: str) -> User | None:
        """按邮箱查询用户（注册查重、找回密码使用）"""
        result = await db.execute(select(User).where(User.email == email))
        return result.scalar_one_or_none()

    @staticmethod
    async def save(db: AsyncSession, user: User) -> User:
        """保存对已有用户的修改（登录时间、个人资料），并刷新为最新值"""
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return user

    @staticmethod
    async def count_chat_sessions(db: AsyncSession, user_id: int) -> int:
        """统计该用户的会话数量（个人中心展示，只统计未删除的会话）"""
        result = await db.execute(
            select(func.count())
            .select_from(ChatSession)
            .where(ChatSession.user_id == user_id, ChatSession.status == 1)
        )
        return int(result.scalar_one())

    @staticmethod
    async def count_diagnosis(db: AsyncSession, user_id: int) -> int:
        """统计该用户的诊断次数"""
        result = await db.execute(
            select(func.count())
            .select_from(DiagnosisRecord)
            .where(DiagnosisRecord.user_id == user_id, DiagnosisRecord.status == 1)
        )
        return int(result.scalar_one())