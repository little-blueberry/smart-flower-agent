import asyncio
from src.plant_agent.infra.database import engine 
from src.plant_agent.common.models import Base     
from src.plant_agent.modules.plant.models import Plant , PlantCategory , PlantDocumentChunk
from src.plant_agent.modules.user.models import User
from src.plant_agent.modules.chat.models import ChatSession , ChatMessage , DiagnosisRecord

from src.plant_agent.rag.models import PlantParentChunk
from src.plant_agent.core.logging import get_logger

logger = get_logger(__name__)

async def init_db() -> None:
    # 开启一个数据库事务
    async with engine.begin() as conn:
        # 异步执行建表动作（扫描所有继承 Base 的模型并建表）
        await conn.run_sync(Base.metadata.create_all)
    logger.info("MySQL 数据表初始化成功~✅️")
    
    # 建议加上这句，建完表后释放连接池
    await engine.dispose()

# 这是 Python 异步脚本的标准执行入口
if __name__ == "__main__":
    asyncio.run(init_db())