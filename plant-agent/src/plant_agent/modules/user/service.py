from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from src.plant_agent.core.exceptions import (
    InvalidCredentialError,
    InvalidRefreshTokenError,
    PermissionDeniedError,
    UsernameExistsError,
)
from src.plant_agent.core.security import (
    create_access_token,
    create_jwt_token,
    decode_refresh_token,
    hash_password,
    verify_password,
)
from .models import User
from .repository import UserRepository
from .schemas import (
    LoginDataResp,
    MeResp,
    RefreshTokenReq,
    RefreshTokenResp,
    RegisterDataResp,
    TokenResp,
    UserInfoResp,
    UserLoginReq,
    UserRegisterReq,
    UserStatsResp,
    UserUpdateReq,
)


class UserService:
    @classmethod
    async def register(cls, db: AsyncSession, req: UserRegisterReq) -> RegisterDataResp:
        # 1. 检查用户名是否已存在
        existing_user = await UserRepository.get_by_username(db, req.username)
        if existing_user:
            # 抛出业务异常，由全局异常处理器转换成 409 / 40901
            raise UsernameExistsError()

        # 2. 创建用户模型并加密密码
        new_user = User(
            username=req.username,
            hashed_password=hash_password(req.password),
            nickname=req.nickname or req.username,
            email=req.email,
        )

        # 3. 存入数据库
        new_user = await UserRepository.create_user(db, new_user)

        # 4. 生成 Token
        token_data = create_jwt_token(new_user.id)

        # 5. 组装返回数据
        return RegisterDataResp(
            user=UserInfoResp.model_validate(new_user),
            token=TokenResp(**token_data),
        )

    @classmethod
    async def login(cls, db: AsyncSession, req: UserLoginReq) -> LoginDataResp:
        """账号密码登录。

        注意：用户不存在与密码错误返回同一个提示，避免被用于枚举系统中已注册的账号。
        """
        # 1. 按用户名或邮箱查询用户
        user = await UserRepository.get_by_account(db, req.account)

        # 2. 校验密码（用户不存在时也走同一分支，保持提示一致）
        if user is None or not verify_password(req.password, user.hashed_password):
            raise InvalidCredentialError()

        # 3. 校验账号状态
        if user.status != 1:
            raise InvalidCredentialError("账号不存在或已注销")
        if not user.is_active:
            raise PermissionDeniedError("账号已被禁用，请联系管理员")

        # 4. 记录本次登录时间
        user.last_login_at = datetime.now()
        user = await UserRepository.save(db, user)

        # 5. 签发令牌并返回
        return LoginDataResp(
            user=UserInfoResp.model_validate(user),
            token=TokenResp(**create_jwt_token(user.id)),
        )

    @classmethod
    async def refresh_token(
        cls, db: AsyncSession, req: RefreshTokenReq
    ) -> RefreshTokenResp:
        """用刷新令牌换取新的访问令牌（无需用户重新输入密码）。"""
        # 1. 校验刷新令牌（类型、签名、有效期）
        user_id = decode_refresh_token(req.refresh_token)

        # 2. 校验用户是否仍然可用，防止注销后旧令牌继续生效
        user = await UserRepository.get_by_id(db, user_id)
        if user is None or user.status != 1:
            raise InvalidRefreshTokenError()

        # 3. 只换发访问令牌
        return RefreshTokenResp(**create_access_token(user.id))

    @classmethod
    async def get_me(cls, db: AsyncSession, user: User) -> MeResp:
        """获取当前登录用户资料，附带会话数/诊断数统计。"""
        stats = UserStatsResp(
            chat_sessions=await UserRepository.count_chat_sessions(db, user.id),
            diagnosis_count=await UserRepository.count_diagnosis(db, user.id),
        )
        return cls._build_me_resp(user, stats)

    @classmethod
    async def update_me(
        cls, db: AsyncSession, user: User, req: UserUpdateReq
    ) -> MeResp:
        """更新个人资料，只更新前端实际提交的字段。"""
        # 1. exclude_none 保证"没传的字段"不会被误清空
        payload = req.model_dump(exclude_none=True)

        # 2. 逐字段赋值后统一提交
        for field, value in payload.items():
            setattr(user, field, value)
        user = await UserRepository.save(db, user)

        # 3. 返回更新后的完整资料，前端可直接刷新顶部用户区
        return await cls.get_me(db, user)

    @classmethod
    def _build_me_resp(cls, user: User, stats: UserStatsResp) -> MeResp:
        """把 ORM 用户对象转换成个人中心响应，邮箱做脱敏处理。"""
        return MeResp(
            id=str(user.id),
            username=user.username,
            nickname=user.nickname,
            avatar_url=user.avatar_url,
            bio=user.bio,
            email=_mask_email(user.email),
            created_at=user.created_at,
            stats=stats,
        )


def _mask_email(email: str | None) -> str | None:
    """邮箱脱敏：gre***@example.com。

    规则：@ 前保留前 3 位（不足 3 位则保留 1 位），其余用 *** 代替。
    """
    if not email or "@" not in email:
        return email

    name, _, domain = email.partition("@")
    keep = name[:3] if len(name) > 3 else name[:1]
    return f"{keep}***@{domain}"
