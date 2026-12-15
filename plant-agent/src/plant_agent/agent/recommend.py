from sqlalchemy import select, or_
from langchain_core.messages import HumanMessage, SystemMessage
from src.plant_agent.agent.schemas import PlantAgentState
from src.plant_agent.infra.database import AsyncSessionFactory
from src.plant_agent.modules.plant.models import Plant
from src.plant_agent.core.logging import get_logger

logger = get_logger(__name__)

class RecommendAgent:
    def __init__(self):
        pass

   

    async def recommend(self, state: PlantAgentState) -> dict:
        logger.info("--- 进入 recommend 节点 ---")
        messages = state.get("messages", [])
        env_profile = state.get("env_profile", {}) or {}
        user_text = messages[-1].content if messages and isinstance(messages[-1].content, str) else ""

        is_pet_safe = any(k in user_text for k in ("宠物", "猫", "狗"))
        is_easy = any(k in user_text for k in ("好养", "新手", "不用经常打理"))

        try:
            async with AsyncSessionFactory() as session:
                stmt = select(Plant).where(Plant.status == 1)

                if is_easy:
                    stmt = stmt.where(Plant.difficulty <= 2)
                if is_pet_safe:
                    # 兼容 NULL 和“无毒”两种写法
                    stmt = stmt.where(or_(Plant.toxicity.is_(None), Plant.toxicity.like("%无毒%")))
                if env_profile.get("sunlight") == "north" or "北" in user_text:
                    stmt = stmt.where(Plant.light_requirement.like("%耐阴%"))

                stmt = stmt.order_by(Plant.difficulty.asc(), Plant.id.asc()).limit(3)
                plants = (await session.execute(stmt)).scalars().all()

                # 兜底：如果没有命中，放宽条件再查
                if not plants:
                    fallback = select(Plant).where(Plant.status == 1).limit(3)
                    plants = (await session.execute(fallback)).scalars().all()

                recommend_data = [
                    {
                        "id": p.id,
                        "name": p.name,
                        "cover_image": p.cover_image,
                        "summary": p.summary,
                        "is_indoor": p.is_indoor,
                    }
                    for p in plants
                ]
                logger.info(f"成功推荐 {len(recommend_data)} 株植物: {[p['name'] for p in recommend_data]}")
                return {"recommended_plants": recommend_data}
        except Exception as e:
            logger.error(f"智能推荐查询失败: {e}", exc_info=True)
            return {"recommended_plants": []}

def init_recommend_agent() -> RecommendAgent:
    return RecommendAgent()