class ApplicationError(Exception):
    """应用业务异常基类。

    统一由 main.py 中的全局异常处理器捕获，转换成下面这种标准响应结构：
        {"code": ..., "message": ..., "data": None, "request_id": ...}

    约定：
        status_code -> HTTP 状态码（语义化，如 404、409）
        code        -> 业务错误码（前端以 code === 0 判断成功）
        message     -> 直接展示给用户的提示语
    """

    status_code: int = 500            # 默认http状态码
    code: int = 50000                 # 默认错误码
    message: str = "服务器内部错误"    # 默认错误信息

    def __init__(self, message: str | None = None) -> None:
        # 允许子类或调用方覆盖默认提示语；不传则沿用类属性里的默认值，
        # 这样全局异常处理器读取 exc.message 时永远能拿到可展示的文案。
        if message:
            self.message = message
        super().__init__(self.message)


# ============ 400 参数类 ============
class ParamError(ApplicationError):
    """业务参数不合法（非 Pydantic 校验能覆盖的场景）"""
    status_code: int = 400
    code: int = 40000
    message: str = "请求参数错误"


# ============ 401 认证类 ============
class AuthError(ApplicationError):
    """未登录 / 凭证无效"""
    status_code: int = 401
    code: int = 40100
    message: str = "请先登录"


class TokenExpiredError(AuthError):
    """访问令牌已过期"""
    code: int = 40101
    message: str = "登录已过期，请重新登录"


class TokenInvalidError(AuthError):
    """令牌签名错误 / 格式错误 / 类型不符"""
    code: int = 40101
    message: str = "登录凭证无效，请重新登录"


class InvalidCredentialError(AuthError):
    """用户名或密码错误"""
    code: int = 40102
    message: str = "用户名或密码错误"


class InvalidRefreshTokenError(AuthError):
    """刷新令牌无效"""
    code: int = 40103
    message: str = "刷新令牌无效或已过期"


# ============ 403 权限类 ============
class PermissionDeniedError(ApplicationError):
    """已登录但无权访问该资源（如访问他人数据）"""
    status_code: int = 403
    code: int = 40300
    message: str = "无权访问该资源"


# ============ 404 不存在类 ============
class NotFoundError(ApplicationError):
    """通用资源不存在"""
    status_code: int = 404
    code: int = 40400
    message: str = "资源不存在"


class PlantNotFoundError(NotFoundError):
    """植物不存在或已下架"""
    code: int = 40401
    message: str = "植物不存在或已下架"


class SessionNotFoundError(NotFoundError):
    """聊天会话不存在"""
    code: int = 40402
    message: str = "会话不存在"


class MessageNotFoundError(NotFoundError):
    """聊天消息不存在"""
    code: int = 40403
    message: str = "消息不存在"


class DiagnosisNotFoundError(NotFoundError):
    """诊断记录不存在"""
    code: int = 40404
    message: str = "诊断记录不存在"


# ============ 409 冲突类 ============
class ConflictError(ApplicationError):
    """资源冲突（如唯一键重复）"""
    status_code: int = 409
    code: int = 40900
    message: str = "资源已存在"


class UsernameExistsError(ConflictError):
    """注册时用户名重复"""
    code: int = 40901
    message: str = "用户名已存在"


class EmailExistsError(ConflictError):
    """注册时邮箱重复"""
    code: int = 40902
    message: str = "邮箱已被注册"


# ============ 50x 外部依赖类 ============
class ExternalServiceError(ApplicationError):
    """外部服务（LLM / 向量库）不可用"""
    status_code: int = 502
    code: int = 50201
    message: str = "模型服务暂时不可用，请稍后重试"


class VectorStoreError(ApplicationError):
    """向量库异常"""
    status_code: int = 502
    code: int = 50202
    message: str = "知识库暂时不可用，请稍后重试"


class ModelTimeoutError(ApplicationError):
    """模型调用超时"""
    status_code: int = 504
    code: int = 50401
    message: str = "模型响应超时，请稍后重试"
