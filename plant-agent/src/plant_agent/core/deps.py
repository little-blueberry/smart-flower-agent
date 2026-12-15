"""FastAPI 公共依赖：从请求头解析 JWT，并加载当前登录用户。

使用方式：
    from src.plant_agent.core.deps import get_current_user

    @router.get("/xxx")
    async def xxx(current_user: User = Depends(get_current_user)):
        ...

设计说明：
    1. 使用 HTTPBearer 自动解析 `Authorization: Bearer <token>`，
       auto_error=False 让我们可以自定义 401 的响应体（统一成 ResponseModel 结构）。
    2. 依赖内部同时注入数据库会话，因此业务接口无需再重复查询用户。
"""

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from src.plant_agent.core.exceptions import AuthError, PermissionDeniedError
from src.plant_agent.core.security import decode_access_token
from src.plant_agent.infra.database import get_session
from src.plant_agent.modules.user.models import User
from src.plant_agent.modules.user.repository import UserRepository

# auto_error=False：未携带 Authorization 时不直接抛 403，而是进入下面的自定义逻辑
bearer_scheme = HTTPBearer(auto_error=False, description="请在请求头携带 Bearer Token")


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[AsyncSession, Depends(get_session)],
) -> User:
    """校验访问令牌并返回当前用户对象。"""
    # 1. 必须携带 Authorization: Bearer xxx
    if credentials is None:
        raise AuthError("未登录或未携带访问令牌")

    # 2. 解析令牌（内部已处理过期、签名错误，失败会抛 401 业务异常）
    user_id = decode_access_token(credentials.credentials)

    # 3. 加载用户：已注销（status=0）视为凭证失效
    user = await UserRepository.get_by_id(db, user_id)
    if user is None or user.status != 1:
        raise AuthError("用户不存在或已注销，请重新登录")

    # 4. 账号被禁用（如违规封号）返回 403，而不是 401，方便前端区分提示
    if not user.is_active:
        raise PermissionDeniedError("账号已被禁用，请联系管理员")

    return user
