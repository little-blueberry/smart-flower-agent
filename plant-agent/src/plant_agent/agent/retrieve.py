from langchain_milvus import Milvus
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from sqlalchemy import or_, select

from src.plant_agent.agent.schemas import PlantAgentState
from src.plant_agent.rag.retriever import PDFRetriever
from src.plant_agent.core.config import settings
from src.plant_agent.core.logging import get_logger
from src.plant_agent.infra.database import AsyncSessionFactory
from src.plant_agent.modules.plant.models import Plant
from pydantic import BaseModel, Field

logger = get_logger(__name__)

# 定义一个结构，让大模型返回判断结果
class QueryComplexity(BaseModel):
    is_complex: bool = Field(description="如果问题涉及病虫害、具体症状、长篇养护原理，则为True；如果是单点事实、属性查询则为False")
    reason: str = Field(description="判断理由")

class RetrieveAgent:
    def __init__(self, pdf_vector_store: Milvus, structured_vector_store: Milvus):
        self.pdf_retriever = PDFRetriever(pdf_vector_store)
        self.structured_vector_store = structured_vector_store
        
        # 初始化一个轻量级模型专门做判断（用便宜的模型，如 qwen-turbo，或就用现在的）
        self.classifier_model = ChatOpenAI(
            model=settings.llm.chat_model,
            api_key=settings.llm.api_key,
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
            temperature=0
        ).with_structured_output(QueryComplexity)
        
        logger.info("自适应双路 RAG 检索节点初始化完成✅️")

    async def _is_complex_query(self, query: str) -> bool:
        """判断问题是否需要查 PDF 长文档"""
        # 1. 极简规则拦截（能省一次大模型调用就省）
        simple_keywords = ["怎么养", "浇水", "多久", "温度", "光照", "有毒吗"]
        complex_keywords = ["发黄", "枯萎", "烂根", "虫", "病", "斑", "怎么办", "抢救"]
        
        if any(k in query for k in complex_keywords):
            return True
        if any(k in query for k in simple_keywords) and len(query) < 15:
            return False
            
        # 2. 如果规则判断不出来，交给大模型判断
        prompt = f"""
        判断用户的问题是否复杂，是否需要查阅长篇的病虫害或专业养护手册。
        问题："{query}"
        """
        try:
            # 打标签：该调用只是内部判定，不能把结构化结果的 reason 流到前端
            result = await self.classifier_model.ainvoke(
                [HumanMessage(content=prompt)],
                config={"tags": ["retrieve_internal"]},
            )
            logger.info(f"大模型路由判断: {'复杂' if result.is_complex else '简单'}，理由: {result.reason}")
            return result.is_complex
        except Exception:
            # 模型失败默认当复杂处理，保证不出错
            return True

    async def retrieve(self, state: PlantAgentState) -> dict:
        logger.info("--- 进入 retrieve 节点 (自适应双路 RAG) ---")
        messages = state.get("messages", [])
        if not messages:
            return {"retrieved_chunks": []}
        
        query = messages[-1].content if isinstance(messages[-1].content, str) else ""
        
        # 拼接识图结果
        vision_result = state.get("vision_result")
        if vision_result and isinstance(vision_result, dict):
            plant_name = vision_result.get("plant_name", "")
            if plant_name:
                query = f"{plant_name} {query}"

        # 0. 识图命中后先回查 MySQL 植物档案：Milvus 没收录该植物时也能给出基础信息
        retrieved_data = []
        profile = await self._query_plant_profile(vision_result)
        if profile:
            retrieved_data.append(profile)
        try:
            # 🚨 核心：判断问题复杂度
            is_complex = await self._is_complex_query(query)

            if is_complex:
                # 难题：主查 PDF 长文档（父子检索），辅查结构化
                logger.info("判定为复杂问题，启动 PDF 深度检索")
                parent_chunks = await self.pdf_retriever.retrieve(query=query, k=2)
                for chunk in parent_chunks:
                    content = (chunk.content or "")[:1500]
                    retrieved_data.append({
                        "source": "PDF养护手册",
                        "content": content
                    })
            else:
                # 简单题：主查结构化数据（速度快，精准）
                logger.info("判定为简单问题，启动结构化快速检索")
                structured_docs = await self.structured_vector_store.asimilarity_search(query, k=3)
                for doc in structured_docs:
                    retrieved_data.append({
                        "source": f"植物百科({doc.metadata.get('plant_name', '')})",
                        "content": (doc.page_content or "")[:800]
                    })
                    
            # 兜底：如果主路没查到东西，补查另一路
            if not retrieved_data:
                logger.warning("主路检索为空，执行兜底交叉检索")
                structured_docs = await self.structured_vector_store.asimilarity_search(query, k=2)
                for doc in structured_docs:
                    retrieved_data.append({"source": "植物百科", "content": doc.page_content})

            return {"retrieved_chunks": retrieved_data}

        except Exception as e:
            logger.error(f"RAG 检索失败: {e}", exc_info=True)
            # 检索失败也要保留已经查到的植物档案，避免整轮回答退化成"资料没有说明"
            return {"retrieved_chunks": retrieved_data}

    async def _query_plant_profile(self, vision_result: dict | None) -> dict | None:
        """按识图得到的植物名回查 MySQL plants 表，整理成一条检索结果。

        只做精确名/别名包含匹配，命中就返回；任何异常都降级为 None，不影响后面的向量检索。
        """
        if not isinstance(vision_result, dict):
            return None

        plant_name = (vision_result.get("plant_name") or "").strip()
        if not plant_name or plant_name in ("未知", "unknown", "无法识别"):
            return None

        try:
            async with AsyncSessionFactory() as session:
                stmt = (
                    select(Plant)
                    .where(Plant.status == 1)
                    .where(or_(Plant.name == plant_name, Plant.alias.contains(plant_name)))
                    .limit(1)
                )
                plant = (await session.execute(stmt)).scalars().first()
                if plant is None:
                    logger.info(f"MySQL 未匹配到植物档案: {plant_name}")
                    return None

                logger.info(f"MySQL 命中植物档案: {plant.name}（识图结果：{plant_name}）")
                content = (
                    f"{plant.name}"
                    f"（别名：{plant.alias or '无'}；拉丁学名：{plant.latin_name or '无'}）\n"
                    f"简介：{plant.summary or '无'}\n"
                    f"光照：{plant.light_requirement or '未知'}；"
                    f"水分：{plant.water_requirement or '未知'}；"
                    f"温度：{plant.temperature_range or '未知'}；"
                    f"毒性：{plant.toxicity or '无记录'}\n"
                    f"详细介绍：{(plant.description or '')[:200]}"
                )
                return {"source": f"植物档案({plant.name})", "content": content}
        except Exception as e:
            logger.warning(f"回查 MySQL 植物档案失败: {e}")
            return None

def init_retrieve_agent(pdf_vector_store: Milvus, structured_vector_store: Milvus) -> RetrieveAgent:
    return RetrieveAgent(pdf_vector_store, structured_vector_store)