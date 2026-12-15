from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.plant_agent.common.schemas import PageData, ResponseModel
from src.plant_agent.core.deps import get_current_user
from src.plant_agent.infra.database import get_session
from src.plant_agent.modules.user.models import User
from .schemas import (
    DiagnosisFeedbackReq,
    DiagnosisListItemResp,
    DiagnosisResultResp,
    DiagnosisType,
)
from .service import DiagnosisService

router = APIRouter(prefix="/api/v1/diagnosis", tags=["智能诊断"])


@router.post(
    "",
    response_model=ResponseModel[DiagnosisResultResp],
    status_code=status.HTTP_201_CREATED,
    summary="植物图片诊断",
)
async def create_diagnosis(
    image: UploadFile = File(..., description="病叶或整株照片，jpg/png/webp，最大 5MB"),
    plant_id: int | None = Form(None, description="已知植物 ID，可提升诊断准确率"),
    description: str | None = Form(None, max_length=200, description="补充描述，如近期浇水频率"),
    session_id: int | None = Form(None, description="关联的会话 ID（可选）"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    """上传植物照片，返回结构化诊断结果。

    说明：
        - 图片格式与大小由上传服务统一校验；
        - 模型不可用时不会返回 500，而是降级成 diagnosis_type=unknown 的记录；
        - session_id 暂不校验归属（会话模块尚未实现）。
    """
    result_data = await DiagnosisService.create(
        db,
        user_id=current_user.id,
        image=image,
        plant_id=plant_id,
        description=description,
        session_id=session_id,
    )
    return ResponseModel(
        code=0,
        message="诊断完成",
        data=result_data,
    )


@router.get(
    "/records",
    response_model=ResponseModel[PageData[DiagnosisListItemResp]],
    summary="诊断历史列表",
)
async def list_diagnosis_records(
    plant_id: int | None = Query(None, description="按植物 ID 过滤"),
    diagnosis_type: DiagnosisType | None = Query(None, description="按诊断类型过滤"),
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页条数"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    """查看自己的诊断历史（按时间倒序）"""
    result_data = await DiagnosisService.list_records(
        db,
        user_id=current_user.id,
        plant_id=plant_id,
        diagnosis_type=diagnosis_type,
        page=page,
        page_size=page_size,
    )
    return ResponseModel(code=0, message="ok", data=result_data)


@router.get(
    "/records/{record_id}",
    response_model=ResponseModel[DiagnosisResultResp],
    summary="诊断详情",
)
async def get_diagnosis_detail(
    record_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    """查看单条诊断记录，仅限本人"""
    result_data = await DiagnosisService.get_detail(
        db, user_id=current_user.id, record_id=record_id
    )
    return ResponseModel(code=0, message="ok", data=result_data)


@router.post(
    "/records/{record_id}/feedback",
    response_model=ResponseModel[dict],
    summary="诊断结果反馈",
)
async def submit_diagnosis_feedback(
    record_id: int,
    req: DiagnosisFeedbackReq,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    """提交"有帮助/不准确"的反馈，用于后续评估模型效果"""
    await DiagnosisService.submit_feedback(
        db,
        user_id=current_user.id,
        record_id=record_id,
        feedback=req.feedback,
    )
    return ResponseModel(code=0, message="感谢反馈", data=None)
