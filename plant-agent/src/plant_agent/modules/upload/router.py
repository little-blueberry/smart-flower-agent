from fastapi import APIRouter, Depends, File, Form, UploadFile, status

from src.plant_agent.common.schemas import ResponseModel
from src.plant_agent.core.deps import get_current_user
from src.plant_agent.modules.user.models import User
from .schemas import UploadImageResp
from .service import UploadService

router = APIRouter(prefix="/api/v1/upload", tags=["图片上传"])


@router.post(
    "/image",
    response_model=ResponseModel[UploadImageResp],
    status_code=status.HTTP_201_CREATED,
    summary="通用图片上传",
)
async def upload_image(
    file: UploadFile = File(..., description="图片文件，支持 jpg/png/webp，最大 5MB"),
    scene: str = Form("chat", description="图片用途：avatar（头像）/ chat（对话）/ diagnosis（诊断）"),
    current_user: User = Depends(get_current_user),  # 仅用于登录校验，防止匿名刷图
):
    """上传头像、聊天图片或诊断图片，返回可访问的相对 URL"""
    result_data = await UploadService.save_image(file, scene)
    return ResponseModel(
        code=0,
        message="上传成功",
        data=result_data,
    )
