from pydantic import BaseModel, EmailStr, Field, model_validator
from datetime import datetime
from src.plant_agent.common.schemas import BaseSchema # 👈 引入你的 BaseSchema

# --- 请求模型 ---
class UserRegisterReq(BaseModel):
    # 请求模型不需要 from_attributes，它只负责接收前端 JSON，所以继承 BaseModel 即可
    username: str = Field(..., min_length=4, max_length=50, pattern=r"^[a-zA-Z]\w*$", description="字母开头，4-50位")
    password: str = Field(..., min_length=8, max_length=32, description="8-32位，至少含字母和数字")
    confirm_password: str = Field(..., description="确认密码")
    nickname: str | None = Field(None, max_length=50)
    email: EmailStr | None = None

    @model_validator(mode="after")
    def check_passwords_match(self):
        if self.password != self.confirm_password:
            raise ValueError("两次输入的密码不一致")
        return self

# --- 响应模型 ---
# 凡是需要从数据库 ORM 对象直接转换的模型，全部继承 之前写的 BaseSchema（在common/schemas里）
class UserInfoResp(BaseSchema):  
    id: str 
    username: str  
    nickname: str | None
    avatar_url: str | None
    bio: str | None
    created_at: datetime
    
    # 如果数据库返回的 id 是 int，而你需要返回 str，可以加个类型强转，Pydantic v2 默认会尝试转换。

class TokenResp(BaseModel):
    # Token 是我自己组装的字典，不需要从 ORM 转换，继承 BaseModel 即可
    access_token: str    # token - 访问令牌  
    refresh_token: str   # token - 刷新令牌 -  access_token 通常有效期很短 所以发一个有效期很长的 refresh_token
    token_type: str = "bearer"  # 是一个固定约定的字符串 前端在拼装 HTTP 请求头时，格式必须严格是 Authorization: Bearer <access_token>
    expires_in: int   # 过期时间

class RegisterDataResp(BaseModel):
    # 这个也是拼装的，继承 BaseModel
    user: UserInfoResp
    token: TokenResp

# ========================= 登录 / 刷新令牌 =========================

class UserLoginReq(BaseModel):
    account: str = Field(..., min_length=4, max_length=120, description="用户名或邮箱")
    password: str = Field(..., min_length=8, max_length=32, description="登录密码")

class LoginDataResp(BaseModel):
    # 登录返回结构与注册保持一致，前端可以用同一套逻辑处理登录态
    user: UserInfoResp
    token: TokenResp

class RefreshTokenReq(BaseModel):
    refresh_token: str = Field(..., description="登录时下发的刷新令牌")

class RefreshTokenResp(BaseModel):
    # 刷新只换发访问令牌，refresh_token 继续沿用原来的（避免刷新次数无限延长登录态）
    access_token: str
    token_type: str = "bearer"
    expires_in: int

# ========================= 个人中心 =========================

class UserStatsResp(BaseModel):
    chat_sessions: int = Field(default=0, description="累计会话数")
    diagnosis_count: int = Field(default=0, description="累计诊断次数")

class MeResp(BaseSchema):
    # 当前登录用户资料（邮箱脱敏后返回，避免直接暴露完整邮箱）
    id: str
    username: str
    nickname: str | None
    avatar_url: str | None
    bio: str | None
    email: str | None = Field(default=None, description="脱敏后的邮箱，如 gre***@example.com")
    created_at: datetime
    stats: UserStatsResp = Field(default_factory=UserStatsResp)

class UserUpdateReq(BaseModel):
    # 所有字段可选，传哪个改哪个；全部为空时由校验器拦截
    nickname: str | None = Field(None, min_length=2, max_length=20, description="昵称，2~20 字")
    avatar_url: str | None = Field(None, max_length=500, description="头像地址，需为上传接口返回的 URL")
    bio: str | None = Field(None, max_length=100, description="个人简介，最多 100 字")

    @model_validator(mode="after")
    def check_at_least_one_field(self):
        # 避免前端提交空对象导致"请求成功但什么都没改"的歧义
        if not any([self.nickname, self.avatar_url, self.bio]):
            raise ValueError("请至少提交一个需要修改的字段")
        return self