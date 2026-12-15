"""安全相关工具：密码哈希 + JWT 令牌的签发与解析。

说明：
    1. 密码使用 bcrypt 单向哈希，数据库中只保存哈希值，永不保存明文。
    2. 令牌分两种类型（放在 payload.type 中区分，防止用 refresh_token 直接访问业务接口）：
       access_token  -> 有效期短（默认 30 分钟），用于访问业务接口
       refresh_token -> 有效期长（7 天），仅用于换取新的 access_token
"""

from datetime import datetime, timedelta, timezone

from jose import ExpiredSignatureError, JWTError, jwt
from passlib.context import CryptContext

from .exceptions import InvalidRefreshTokenError, TokenExpiredError, TokenInvalidError
from .settings import settings

# 密码加密上下文：schemes 指定使用 bcrypt 算法
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# 令牌有效期（秒）
ACCESS_TOKEN_EXPIRE_SECONDS = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
REFRESH_TOKEN_EXPIRE_SECONDS = 7 * 24 * 60 * 60

# 令牌类型标记
TOKEN_TYPE_ACCESS = "access"
TOKEN_TYPE_REFRESH = "refresh"


def hash_password(raw_password: str) -> str:
    """把明文密码加密成 bcrypt 哈希串。"""
    return pwd_context.hash(raw_password)


def verify_password(raw_password: str, hashed_password: str) -> bool:
    """校验明文密码与数据库中的哈希是否匹配。

    注意：历史数据若存在非 bcrypt 格式的哈希，passlib 会抛 ValueError，
    这里统一转成 False，避免把内部异常暴露成 500。
    """
    try:
        return pwd_context.verify(raw_password, hashed_password)
    except ValueError:
        return False


def _create_token(user_id: int, token_type: str, expires_seconds: int) -> str:
    """签发单个 JWT 令牌。

    payload 中的标准字段：
        sub -> 主体，这里存用户 ID（JWT 规范要求是字符串）
        iat -> 签发时间
        exp -> 过期时间
        type-> 自定义字段，用于区分 access / refresh
    """
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "type": token_type,
        "iat": now,
        "exp": now + timedelta(seconds=expires_seconds),
    }
    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


def create_jwt_token(user_id: int) -> dict:
    """登录/注册成功后下发的一对令牌（保持原有返回结构不变）。"""
    return {
        "access_token": _create_token(
            user_id, TOKEN_TYPE_ACCESS, ACCESS_TOKEN_EXPIRE_SECONDS
        ),
        "refresh_token": _create_token(
            user_id, TOKEN_TYPE_REFRESH, REFRESH_TOKEN_EXPIRE_SECONDS
        ),
        "token_type": "bearer",
        "expires_in": ACCESS_TOKEN_EXPIRE_SECONDS,
    }


def create_access_token(user_id: int) -> dict:
    """用刷新令牌换发新的访问令牌时使用。"""
    return {
        "access_token": _create_token(
            user_id, TOKEN_TYPE_ACCESS, ACCESS_TOKEN_EXPIRE_SECONDS
        ),
        "token_type": "bearer",
        "expires_in": ACCESS_TOKEN_EXPIRE_SECONDS,
    }


def decode_jwt_token(token: str) -> dict:
    """解析并校验令牌签名与有效期，返回 payload。

    校验失败时抛出业务异常（401），由全局异常处理器统一转换，
    调用方无需再写 try/except。
    """
    try:
        return jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except ExpiredSignatureError as exc:
        # exp 已过期
        raise TokenExpiredError() from exc
    except JWTError as exc:
        # 签名错误、格式错误、算法不匹配等
        raise TokenInvalidError() from exc


def decode_access_token(token: str) -> int:
    """解析访问令牌并返回用户 ID。"""
    payload = decode_jwt_token(token)
    if payload.get("type") != TOKEN_TYPE_ACCESS:
        raise TokenInvalidError("令牌类型错误，请使用访问令牌")
    return _parse_user_id(payload)


def decode_refresh_token(token: str) -> int:
    """解析刷新令牌并返回用户 ID。"""
    payload = decode_jwt_token(token)
    if payload.get("type") != TOKEN_TYPE_REFRESH:
        raise InvalidRefreshTokenError()
    return _parse_user_id(payload)


def _parse_user_id(payload: dict) -> int:
    """从 payload 的 sub 字段中取出用户 ID，异常时按无效令牌处理。"""
    subject = payload.get("sub")
    if not subject:
        raise TokenInvalidError()
    try:
        return int(subject)
    except (TypeError, ValueError) as exc:
        raise TokenInvalidError() from exc
