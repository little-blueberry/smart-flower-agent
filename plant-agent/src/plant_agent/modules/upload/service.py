from datetime import datetime
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile

from src.plant_agent.core.config import APP_ROOT
from src.plant_agent.core.exceptions import ParamError
from .image_utils import detect_image_format, read_image_size
from .schemas import UploadImageResp

# 单张图片大小上限：5MB
MAX_IMAGE_SIZE = 5 * 1024 * 1024

# 静态资源根目录（/static 由 main.py 挂载到该目录）
STATIC_DIR = APP_ROOT / "static"

# 允许的图片用途：分别落到不同子目录，便于后续做清理策略（如头像长期保留、诊断图片 30 天清理）
SCENE_WHITELIST = {"avatar", "chat", "diagnosis"}

# 真实格式 -> (保存后缀, MIME 类型)
FORMAT_META = {
    "jpeg": ("jpg", "image/jpeg"),
    "png": ("png", "image/png"),
    "webp": ("webp", "image/webp"),
}


class UploadService:
    """图片上传服务：校验、落盘、返回访问地址。

    诊断接口也复用这里的 validate_image / persist，
    避免两处各写一遍格式校验逻辑。
    """

    @classmethod
    async def validate_image(
        cls, file: UploadFile
    ) -> tuple[bytes, str, str, int | None, int | None]:
        """校验图片并返回 (二进制内容, 后缀, MIME, 宽, 高)。

        校验链路：非空 -> 大小 -> 真实格式（读文件头，不信任后缀）-> 尺寸解析。
        """
        # 1. 多读 1 字节用于判断是否超限，避免把超大文件全部读进内存
        data = await file.read(MAX_IMAGE_SIZE + 1)
        if not data:
            raise ParamError("上传文件为空")

        # 2. 大小校验
        if len(data) > MAX_IMAGE_SIZE:
            raise ParamError("图片大小不能超过 5MB")

        # 3. 格式校验：以文件头为准
        fmt = detect_image_format(data)
        if fmt is None:
            raise ParamError("图片格式不支持，仅允许 jpg/png/webp")

        # 4. 解析宽高（失败返回 None，不阻断上传）
        width, height = read_image_size(data, fmt)
        suffix, mime = FORMAT_META[fmt]
        return data, suffix, mime, width, height

    @classmethod
    def persist(cls, data: bytes, suffix: str, scene: str) -> str:
        """把图片写入磁盘，返回可直接访问的相对 URL。

        目录规则：static/uploads/{scene}/{yyyy}/{MM}/{dd}/{uuid}.{ext}
        按日期分目录，避免单目录文件过多导致磁盘检索变慢。
        """
        now = datetime.now()
        relative_dir = Path("uploads") / scene / f"{now:%Y}" / f"{now:%m}" / f"{now:%d}"
        target_dir = STATIC_DIR / relative_dir
        target_dir.mkdir(parents=True, exist_ok=True)

        filename = f"{uuid4().hex}.{suffix}"
        (target_dir / filename).write_bytes(data)

        # as_posix() 保证在 Windows 下也返回 / 分隔的 URL
        return f"/static/{relative_dir.as_posix()}/{filename}"

    @classmethod
    async def save_image(
        cls, file: UploadFile, scene: str = "chat"
    ) -> UploadImageResp:
        """上传接口的完整流程。"""
        # 1. 用途白名单校验
        if scene not in SCENE_WHITELIST:
            raise ParamError(f"不支持的图片用途，仅允许 {sorted(SCENE_WHITELIST)}")

        # 2. 校验 + 落盘
        data, suffix, mime, width, height = await cls.validate_image(file)
        url = cls.persist(data, suffix, scene)

        return UploadImageResp(
            url=url,
            width=width,
            height=height,
            size=len(data),
            mime=mime,
        )
