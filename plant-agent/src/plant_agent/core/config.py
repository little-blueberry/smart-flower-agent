from pathlib import Path

#  quote_plus 是 Python 内置标准库 urllib 里面的一个函数。
#  它的作用是把字符串里的特殊字符（比如密码里的 @、#、/）进行 URL 编码，防止拼接成数据库连接字符串时发生解析错误。 
from urllib.parse import quote_plus  

from pydantic import Field, computed_field, PostgresDsn
from pydantic_settings import BaseSettings, SettingsConfigDict

# 以当前文件为基准，找向上2级的父目录，也就是项目的根目录
APP_ROOT = Path(__file__).resolve().parents[3]

class EnvSettings(BaseSettings):
    """公共settings，配置.env文件位置"""
    model_config = SettingsConfigDict(
        env_file=(APP_ROOT / ".env",),
        env_file_encoding="utf-8",
        extra="ignore",  # settings中未定义的字段被忽略
    )

class AppSettings(EnvSettings):
    """应用相关设置"""
    name: str = Field(alias="APP_NAME")
    host: str = Field(alias="APP_HOST", default="127.0.0.1")
    port: int = Field(alias="APP_PORT", default=8001)
    debug: bool = Field(alias="APP_DEBUG", default=True, description="是否开启FastAPI的DEBUG模式")

class DatabaseSettings(EnvSettings):
    """数据库相关设置"""
    host: str = Field(alias="DB_HOST", default="localhost")
    port: int = Field(alias="DB_PORT", default=3306)
    name: str = Field(alias="DB_NAME", default="plant_agent_db")
    user: str = Field(alias="DB_USER", default="root")
    password: str = Field(alias="DB_PASSWORD", default="")
    echo: bool = Field(alias="DB_ECHO", default=False)
    pool_size: int = Field(alias="DB_POOL_SIZE", default=5)
    max_overflow: int = Field(alias="DB_MAX_OVERFLOW", default=10)
    pool_recycle: int = Field(alias="DB_POOL_RECYCLE", default=1800)

    @computed_field
    @property
    def url(self) -> str:
        # 自动拼接URL路径
        # 对用户名和密码进行转义，防止特殊字符报错
        safe_user = quote_plus(self.user)
        safe_password = quote_plus(self.password)
        # 拼接 MySQL 异步连接串
        return f"mysql+asyncmy://{safe_user}:{safe_password}@{self.host}:{self.port}/{self.name}?charset=utf8mb4"

    

class LLMSettings(EnvSettings):
    """模型相关配置"""
    api_key: str = Field(alias="DASHSCOPE_API_KEY")
    chat_model: str = Field(alias="CHAT_MODEL", default="qwen3.8-flash")
    # 视觉大模型 （用于识图 这里填了 qwen3-vl-plus）
    vlm_model: str = Field(alias="VISION_MODEL", default="qwen3-vl-plus")
    # OpenAI 兼容协议的接口地址：默认走阿里云百炼（通义千问），换成其它厂商只需改环境变量
    base_url: str = Field(
        alias="LLM_BASE_URL",
        default="https://dashscope.aliyuncs.com/compatible-mode/v1",
        description="模型服务的 OpenAI 兼容地址（不带 /chat/completions）",
    )

class LoggingSettings(EnvSettings):
    """日志相关配置"""
    level: str = Field(alias="LOGGING_LEVEL", default="INFO") # 可选值：DEBUG、INFO、WARNING、ERROR、CRITICAL


class RAGSettings(EnvSettings):
    """RAG相关配置"""
    mineru_token :str = Field(alias="MINERU_TOKEN")
    milvus_host: str = Field(alias="MILVUS_HOST", default="127.0.0.1")
    milvus_port: int = Field(alias="MILVUS_PORT", default=19530)

    @computed_field
    @property
    def milvus_url(self) -> str:
        return f"http://{self.milvus_host}:{self.milvus_port}"



class Settings(BaseSettings):
    app: AppSettings = Field(default_factory=AppSettings)
    db: DatabaseSettings = Field(default_factory=DatabaseSettings)
    llm: LLMSettings = Field(default_factory=LLMSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    rag: RAGSettings = Field(default_factory=RAGSettings)

    

# 项目启动直接初始化
settings = Settings()