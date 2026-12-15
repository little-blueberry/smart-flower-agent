import aiosqlite
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from src.plant_agent.core.logging import get_logger

logger = get_logger(__name__)

# 声明全局变量，供整个应用共享
_sqlite_conn = None
_checkpointer = None

"""
AsyncSqliteSaver 是 LangGraph 官方写好的底层类。
当调用 checkpointer.setup() 时，它会在 checkpoints.db 这个文件里自动创建几张完全固定结构的表（通常是 checkpoints 和 writes 等）
"""
async def init_checkpointer() -> AsyncSqliteSaver:
    """1. 异步初始化 SQLite 连接和 Checkpointer"""
    global _sqlite_conn, _checkpointer # global 告诉 Python，在函数内部修改的变量，是函数外面（全局）的那个变量，而不是在函数内部新建一个同名的局部变量
    
    # 连接本地 SQLite 文件
    _sqlite_conn = await aiosqlite.connect("checkpoints.db")
    
    # 实例化并建表
    _checkpointer = AsyncSqliteSaver(_sqlite_conn)
    # 初始化表结构
    await _checkpointer.setup() 
    
    logger.info("Checkpointer (SQLite) 初始化成功~✅️")
    return _checkpointer

async def close_checkpointer() -> None:
    """2. 关闭 SQLite 连接池"""
    global _sqlite_conn
    if _sqlite_conn:
        await _sqlite_conn.close()
        logger.info("✅ Checkpointer (SQLite) 已关闭！")