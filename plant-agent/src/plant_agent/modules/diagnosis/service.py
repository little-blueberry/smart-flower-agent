import time

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from src.plant_agent.common.schemas import PageData
from src.plant_agent.core.config import settings
from src.plant_agent.core.exceptions import (
    ApplicationError,
    DiagnosisNotFoundError,
    PermissionDeniedError,
    PlantNotFoundError,
)
from src.plant_agent.core.logging import get_logger
from src.plant_agent.modules.chat.models import DiagnosisRecord
from src.plant_agent.modules.plant.models import Plant
from src.plant_agent.modules.plant.repository import PlantRepository
from src.plant_agent.modules.upload.service import UploadService
from .repository import DiagnosisRepository
from .schemas import (
    DiagnosisListItemResp,
    DiagnosisPlantResp,
    DiagnosisResultResp,
    DiagnosisSuggestion,
)
from .vision import analyze_plant_image

logger = get_logger(__name__)

# 诊断类型 -> 中文名称（前端直接展示，避免前端再维护一份映射）
DIAGNOSIS_LABELS = {
    "lack_water": "缺水",
    "over_water": "浇水过多 / 疑似烂根",
    "lack_light": "光照不足",
    "sunburn": "强光灼伤",
    "nutrient": "营养缺素",
    "pest": "虫害",
    "disease": "病害",
    "healthy": "健康",
    "unknown": "无法确定",
}

# 严重程度 -> 中文名称
SEVERITY_LABELS = {1: "极轻微", 2: "轻度", 3: "中度", 4: "重度", 5: "严重"}


class DiagnosisService:
    @classmethod
    async def create(
        cls,
        db: AsyncSession,
        *,
        user_id: int,
        image: UploadFile,
        plant_id: int | None = None,
        description: str | None = None,
        session_id: int | None = None,
    ) -> DiagnosisResultResp:
        """发起图片诊断：校验图片 -> 视觉推理 -> 归一化结果 -> 落库。"""
        # 1. 校验并保存图片（复用上传服务，保证格式与大小规则一致）
        data, suffix, mime, _, _ = await UploadService.validate_image(image)
        image_url = UploadService.persist(data, suffix, "diagnosis")

        # 2. 若用户指定了植物，先确认它存在（不存在直接 404，避免脏数据）
        plant: Plant | None = None
        if plant_id is not None:
            row = await PlantRepository.get_by_id(db, plant_id)
            if row is None:
                raise PlantNotFoundError()
            plant = row[0]

        # 3. 调用视觉模型。失败不抛给前端，而是降级成 unknown（仍返回 200，符合"无法确定"的产品约定）
        started_at = time.perf_counter()
        try:
            ai_result = await analyze_plant_image(
                data,
                mime,
                description=description,
                plant_name=plant.name if plant else None,
            )
        except ApplicationError as exc:
            logger.warning("图片诊断降级", user_id=user_id, error=exc.message)
            ai_result = cls._fallback_result(exc.message)
        latency_ms = int((time.perf_counter() - started_at) * 1000)

        # 4. 归一化模型输出（防止枚举漂移、越界数值写坏统计口径）
        diagnosis_type = cls._normalize_type(ai_result.get("diagnosis_type"))
        severity = cls._clamp_int(ai_result.get("severity"), 1, 5)
        confidence = cls._clamp_float(ai_result.get("confidence"))
        suggestions = cls._normalize_suggestions(ai_result.get("suggestions"))
        symptom_tags = cls._normalize_tags(ai_result.get("symptom_tags"))
        plant_name_raw = (ai_result.get("plant_name") or "").strip() or None

        # 5. 未指定植物时，用识别出的名称去库里对齐，命中则记录 plant_id（方便后续"复诊对比"）
        if plant is None and plant_name_raw and plant_name_raw != "unknown":
            plant = await PlantRepository.get_exact_by_name(db, plant_name_raw)

        # 6. 落库
        record = DiagnosisRecord(
            user_id=user_id,
            session_id=session_id,
            plant_id=plant.id if plant else None,
            plant_name_raw=plant_name_raw,
            image_url=image_url,
            symptom_tags=symptom_tags,
            diagnosis_type=diagnosis_type,
            severity=severity,
            confidence=confidence,
            conclusion=ai_result.get("conclusion"),
            suggestions=suggestions,
            raw_ai_response=ai_result,
            model_name=settings.llm.vision_model,
            latency_ms=latency_ms,
        )
        record = await DiagnosisRepository.create(db, record)

        return cls._build_result(record, plant)

    @classmethod
    async def list_records(
        cls,
        db: AsyncSession,
        *,
        user_id: int,
        plant_id: int | None,
        diagnosis_type: str | None,
        page: int,
        page_size: int,
    ) -> PageData[DiagnosisListItemResp]:
        """我的诊断历史（只返回当前用户自己的记录）"""
        rows, total = await DiagnosisRepository.list_records(
            db,
            user_id=user_id,
            plant_id=plant_id,
            diagnosis_type=diagnosis_type,
            page=page,
            page_size=page_size,
        )

        items = [
            DiagnosisListItemResp(
                id=str(record.id),
                plant_id=str(record.plant_id) if record.plant_id else None,
                plant_name=plant_name,
                image_url=record.image_url,
                diagnosis_type=record.diagnosis_type or "unknown",
                diagnosis_label=DIAGNOSIS_LABELS.get(
                    record.diagnosis_type or "unknown", "无法确定"
                ),
                severity=record.severity,
                confidence=float(record.confidence) if record.confidence is not None else None,
                created_at=record.created_at,
            )
            for record, plant_name in rows
        ]

        return PageData[DiagnosisListItemResp](
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            has_next=page * page_size < total,
        )

    @classmethod
    async def get_detail(
        cls, db: AsyncSession, *, user_id: int, record_id: int
    ) -> DiagnosisResultResp:
        """诊断详情：只能查看自己的记录"""
        row = await DiagnosisRepository.get_by_id(db, record_id)
        if row is None:
            raise DiagnosisNotFoundError()

        record, _ = row
        cls._check_owner(record, user_id)

        # 详情需要植物完整信息，这里按需再查一次（详情接口调用频率远低于列表）
        plant = None
        if record.plant_id:
            plant_row = await PlantRepository.get_by_id(db, record.plant_id)
            plant = plant_row[0] if plant_row else None

        return cls._build_result(record, plant, plant_name=record.plant_name_raw)

    @classmethod
    async def submit_feedback(
        cls, db: AsyncSession, *, user_id: int, record_id: int, feedback: int
    ) -> None:
        """用户反馈诊断是否准确（用于后续评估模型效果）"""
        row = await DiagnosisRepository.get_by_id(db, record_id)
        if row is None:
            raise DiagnosisNotFoundError()

        record, _ = row
        cls._check_owner(record, user_id)

        record.feedback = feedback
        await DiagnosisRepository.save(db, record)

    # ==================== 私有方法 ====================

    @classmethod
    def _check_owner(cls, record: DiagnosisRecord, user_id: int) -> None:
        """校验记录归属，防止通过枚举 ID 查看他人诊断"""
        if record.user_id != user_id:
            raise PermissionDeniedError()

    @classmethod
    def _build_result(
        cls,
        record: DiagnosisRecord,
        plant: Plant | None,
        plant_name: str | None = None,
    ) -> DiagnosisResultResp:
        """ORM -> 诊断结果响应。"""
        diagnosis_type = record.diagnosis_type or "unknown"
        display_name = plant.name if plant else (plant_name or record.plant_name_raw)

        return DiagnosisResultResp(
            record_id=str(record.id),
            plant=DiagnosisPlantResp(
                plant_id=str(plant.id) if plant else None,
                plant_name=display_name,
                confidence=float(record.confidence) if record.confidence is not None else None,
            ),
            diagnosis_type=diagnosis_type,
            diagnosis_label=DIAGNOSIS_LABELS.get(diagnosis_type, "无法确定"),
            severity=record.severity,
            severity_label=SEVERITY_LABELS.get(record.severity) if record.severity else None,
            confidence=float(record.confidence) if record.confidence is not None else None,
            symptom_tags=record.symptom_tags or [],
            conclusion=record.conclusion,
            suggestions=[
                DiagnosisSuggestion(**item) for item in (record.suggestions or [])
            ],
            image_url=record.image_url,
            model_name=record.model_name,
            latency_ms=record.latency_ms,
            created_at=record.created_at,
        )

    @staticmethod
    def _fallback_result(reason: str) -> dict:
        """模型不可用时的兜底结果：仍然生成一条可查看的记录，而不是直接报错。"""
        return {
            "plant_name": "unknown",
            "diagnosis_type": "unknown",
            "severity": 1,
            "confidence": 0.0,
            "symptom_tags": [],
            "conclusion": f"图片诊断服务暂时不可用（{reason}），本次未能给出结论。",
            "suggestions": [
                {
                    "priority": 1,
                    "action": "稍后重新上传清晰照片再试一次",
                    "reason": "诊断依赖图片识别服务",
                }
            ],
        }

    @staticmethod
    def _normalize_type(value) -> str:
        """诊断类型归一化：不在枚举内一律按 unknown 处理，保证统计口径干净。"""
        return value if value in DIAGNOSIS_LABELS else "unknown"

    @staticmethod
    def _clamp_int(value, minimum: int, maximum: int) -> int | None:
        """把模型返回的整数限制在合法区间内。"""
        try:
            number = int(value)
        except (TypeError, ValueError):
            return None
        return max(minimum, min(maximum, number))

    @staticmethod
    def _clamp_float(value) -> float | None:
        """置信度限制在 0~1，保留两位小数（与数据库 NUMERIC(3,2) 对齐）。"""
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        return round(max(0.0, min(1.0, number)), 2)

    @staticmethod
    def _normalize_suggestions(raw) -> list[dict]:
        """把模型返回的建议统一成 {priority, action, reason} 结构。

        模型可能返回字符串数组，也可能返回对象数组，这里都兼容。
        """
        suggestions: list[dict] = []
        if isinstance(raw, list):
            for index, item in enumerate(raw[:5], start=1):
                if isinstance(item, dict):
                    action = str(item.get("action") or "").strip()
                    if not action:
                        continue
                    suggestions.append(
                        {
                            "priority": item.get("priority") or index,
                            "action": action,
                            "reason": item.get("reason"),
                        }
                    )
                elif isinstance(item, str) and item.strip():
                    suggestions.append(
                        {"priority": index, "action": item.strip(), "reason": None}
                    )

        # 兜底：模型没给建议时，至少给一条可执行的观察动作
        if not suggestions:
            suggestions.append(
                {
                    "priority": 1,
                    "action": "连续观察 3~5 天并记录叶片变化",
                    "reason": "信息不足时先建立观察基线",
                }
            )
        return suggestions

    @staticmethod
    def _normalize_tags(raw) -> list[str]:
        """症状标签：只保留字符串，最多 4 个。"""
        if not isinstance(raw, list):
            return []
        return [str(tag).strip() for tag in raw if str(tag).strip()][:4]
