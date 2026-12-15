from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.plant_agent.core.deps import get_current_user
from src.plant_agent.infra.database import get_session  # 你的数据库注入依赖
from src.plant_agent.common.schemas import ResponseModel  # 统一响应外壳
from .models import User
from .schemas import (
    LoginDataResp,
    MeResp,
    RefreshTokenReq,
    RefreshTokenResp,
    RegisterDataResp,
    UserLoginReq,
    UserRegisterReq,
    UserUpdateReq,
)
from .service import UserService

router = APIRouter(prefix="/api/v1/auth", tags=["用户板块"])


@router.post(
    "/register",
    response_model=ResponseModel[RegisterDataResp],
    status_code=status.HTTP_201_CREATED,
    summary="用户注册",
)
async def register(
    req: UserRegisterReq,
    db: AsyncSession = Depends(get_session),
):
    """用户注册接口，成功后直接返回 Token"""
    # 调用 service 层执行注册逻辑
    result_data = await UserService.register(db, req)

    # 包装成统一响应格式返回
    return ResponseModel(
        code=0,
        message="注册成功",
        data=result_data,
    )


@router.post(
    "/login",
    response_model=ResponseModel[LoginDataResp],
    summary="用户登录",
)
async def login(
    req: UserLoginReq,
    db: AsyncSession = Depends(get_session),
):
    """用户名/邮箱 + 密码登录，返回访问令牌与刷新令牌"""
    result_data = await UserService.login(db, req)
    return ResponseModel(
        code=0,
        message="登录成功",
        data=result_data,
    )


@router.post(
    "/refresh",
    response_model=ResponseModel[RefreshTokenResp],
    summary="刷新访问令牌",
)
async def refresh_token(
    req: RefreshTokenReq,
    db: AsyncSession = Depends(get_session),
):
    """用 refresh_token 换取新的 access_token"""
    result_data = await UserService.refresh_token(db, req)
    return ResponseModel(
        code=0,
        message="ok",
        data=result_data,
    )


@router.get(
    "/me",
    response_model=ResponseModel[MeResp],
    summary="获取当前用户信息",
)
async def get_me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    """首页顶部用户区：头像、昵称、个人统计"""
    result_data = await UserService.get_me(db, current_user)
    return ResponseModel(
        code=0,
        message="ok",
        data=result_data,
    )


@router.put(
    "/me",
    response_model=ResponseModel[MeResp],
    summary="更新个人资料",
)
async def update_me(
    req: UserUpdateReq,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    """修改昵称 / 头像 / 个人简介"""
    result_data = await UserService.update_me(db, current_user, req)
    return ResponseModel(
        code=0,
        message="资料已更新",
        data=result_data,
    )
