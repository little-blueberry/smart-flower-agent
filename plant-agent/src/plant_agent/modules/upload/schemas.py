from pydantic import BaseModel, Field


class UploadImageResp(BaseModel):
    """上传成功后返回的图片信息，前端可直接用于预览与回填。"""

    url: str = Field(..., description="相对访问路径，如 /static/uploads/chat/2026/12/03/xxx.jpg")
    width: int | None = Field(default=None, description="图片宽度，解析失败时为 null")
    height: int | None = Field(default=None, description="图片高度，解析失败时为 null")
    size: int = Field(..., description="文件大小，单位字节")
    mime: str = Field(..., description="真实 MIME 类型，如 image/jpeg")
