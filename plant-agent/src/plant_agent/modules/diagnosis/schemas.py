from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from src.plant_agent.common.schemas import BaseSchema

# 诊断类型枚举（与数据库 diagnosis_records.diagnosis_type 保持一致）
DiagnosisType = Literal[
    "lack_water",   # 缺水
    "over_water",   # 水涝 / 烂根
    "lack_light",   # 光照不足
    "sunburn",      # 强光灼伤
    "nutrient",     # 缺素
    "pest",         # 虫害
    "disease",      # 病害
    "healthy",      # 健康
    "unknown",      # 无法判定
]


# ========================= 发起诊断的响应 =========================

class DiagnosisPlantResp(BaseModel):
    """诊断时识别到的植物信息（库中未收录时 plant_id 为 null）"""

    plant_id: str | None = Field(default=None, description="匹配到的植物 ID")
    plant_name: str | None = Field(default=None, description="识别出的植物名称")
    confidence: float | None = Field(default=None, description="识别/诊断整体置信度")


class DiagnosisSuggestion(BaseModel):
    """处理建议：按优先级排序，便于前端做步骤条展示"""

    priority: int = Field(..., description="优先级，1 为最优先")
    action: str = Field(..., description="具体要做的事")
    reason: str | None = Field(default=None, description="这样做的原因")


class DiagnosisResultResp(BaseModel):
    record_id: str
    plant: DiagnosisPlantResp
    diagnosis_type: str
    diagnosis_label: str = Field(..., description="诊断类型的中文名称")
    severity: int | None = Field(default=None, description="严重程度 1~5")
    severity_label: str | None = Field(default=None, description="严重程度的中文名称")
    confidence: float | None = None
    symptom_tags: list[str] = Field(default_factory=list)
    conclusion: str | None = None
    suggestions: list[DiagnosisSuggestion] = Field(default_factory=list)
    image_url: str
    model_name: str | None = None
    latency_ms: int | None = None
    created_at: datetime


# ========================= 诊断历史 =========================

class DiagnosisListItemResp(BaseModel):
    id: str
    plant_id: str | None = None
    plant_name: str | None = None
    image_url: str
    diagnosis_type: str
    diagnosis_label: str
    severity: int | None = None
    confidence: float | None = None
    created_at: datetime


# ========================= 反馈 =========================

class DiagnosisFeedbackReq(BaseModel):
    # 只保留 1 / -1 两种取值，避免前端传 0、5 之类的无意义值
    feedback: Literal[1, -1] = Field(..., description="1 有帮助 / -1 不准确")
