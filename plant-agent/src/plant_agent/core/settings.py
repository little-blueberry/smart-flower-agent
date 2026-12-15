# core/settings.py
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    # 定义配置项，类型会自动从 .env 文件中解析
    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # 告诉 pydantic 去哪里找 .env 文件
    # extra="ignore"：.env 里还有 app/db/llm 等其它配置项，
    # 本类只关心 JWT 相关字段，其余字段必须忽略，否则启动时会报 extra_forbidden
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

# 实例化配置对象，方便其他模块导入使用
settings = Settings()