import base64
import mimetypes

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field
from src.plant_agent.agent.schemas import PlantAgentState
from src.plant_agent.core.config import settings
from src.plant_agent.core.logging import get_logger
from src.plant_agent.modules.upload.service import STATIC_DIR

logger = get_logger(__name__)


def _to_model_image_url(url: str) -> str:
    """把本地 /static 图片转成 base64 data URI。

    视觉模型在公网，访问不到本机的相对路径，必须先内联成 base64；
    http(s) 地址和已经是 base64 的直接透传。
    """
    if url.startswith(("http://", "https://", "data:")):
        return url

    path = STATIC_DIR / url.removeprefix("/static/")
    if not path.exists():
        logger.warning(f"图片文件不存在，按原样传给模型: {url}")
        return url

    mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
    encoded = base64.b64encode(path.read_bytes()).decode()
    return f"data:{mime};base64,{encoded}"

# 1. 定义视觉模型必须返回的结构化结果
class VisionResult(BaseModel):
    plant_name: str = Field(description="识别出的植物中文名，若无法识别填'未知'")
    latin_name: str | None = Field(default=None, description="拉丁学名，若未知填None")
    category: str | None = Field(default=None, description="植物分类，如观叶植物、多肉等")
    is_indoor: bool | None = Field(default=None, description="是否适合室内家养，判断不出填None")
    features: str | None = Field(
        default=None, description="形态特点：叶片、花朵、株型等，150字以内"
    )
    light: str | None = Field(default=None, description="光照需求，如散射光、耐阴、全日照")
    water: str | None = Field(default=None, description="浇水需求，如见干见湿、每周一次")
    temperature: str | None = Field(default=None, description="适宜温度区间，如15-25℃")
    health_status: str = Field(description="健康状态评估，如健康、缺水、烂根、虫害等")
    confidence: float = Field(description="识别置信度，0.0到1.0之间")
    suggestions: list[str] = Field(default_factory=list, description="基于图片的初步养护/抢救建议")

class VisionAgent:
    def __init__(self):
        # 初始化视觉大模型
        self.model = ChatOpenAI(
            model=settings.llm.vlm_model, 
            base_url=settings.llm.base_url,
            api_key=settings.llm.api_key,
            temperature=0.1,
        ).with_structured_output(VisionResult)
        logger.info("多模态视觉识别节点初始化完成✅️")

    async def analyze_image(self, state: PlantAgentState) -> dict:
        logger.info("--- 进入 vision 节点 ---")
        input_images = state.get("input_images", [])
        messages = state.get("messages", [])
        
        if not input_images:
            logger.warning("vision 节点被触发，但没有找到图片")
            return {"vision_result": {"error": "未提供图片"}}
            
        # 获取用户伴随图片的文字描述（content 可能是多模态列表，非字符串时忽略）
        raw_content = messages[-1].content if messages else ""
        user_text = raw_content if isinstance(raw_content, str) else ""

        # 取出第一张图片并转成模型可访问的形式（/static/... -> base64 data URI）
        img_url = _to_model_image_url(input_images[0])
        
        prompt_text = (
            "请仔细观察这张图片，完成两件事：\n"
            "1. 识别植物种类并诊断健康状况；\n"
            "2. 结合你的植物学知识，补充该植物的形态特点（features）、学名、分类、"
            "是否适合家养（is_indoor）以及光照（light）、水分（water）、温度（temperature）等习性。\n"
            "以上补充信息属于通用常识，可以合理推断；确实无法判断的字段填 null，不要编造具体数值。\n"
            f"用户的补充描述是：{user_text or '无'}"
        )
        
        # 构造多模态消息格式
        message_content = [
            {"type": "text", "text": prompt_text},
            {"type": "image_url", "image_url": {"url": img_url}}
        ]
        
        try:
            # 调用大模型
            result: VisionResult = await self.model.ainvoke([HumanMessage(content=message_content)])
            
            # 将 Pydantic 对象转为字典存入 State
            result_dict = result.model_dump()
            logger.info(f"视觉识别成功: {result_dict['plant_name']}, 健康状态: {result_dict['health_status']}")
            
            return {"vision_result": result_dict}
            
        except Exception as e:
            logger.error(f"视觉识别失败: {e}", exc_info=True)
            return {"vision_result": {"error": "图像识别服务暂时不可用"}}

# 初始化函数
def init_vision_agent() -> VisionAgent:
    return VisionAgent()