from uuid import UUID
from sqlalchemy import String, Text, CHAR
from sqlalchemy.orm import Mapped, mapped_column
from src.plant_agent.common.models import Base, CreateAtMixin

class PlantParentChunk(Base, CreateAtMixin):
    """植物手册 PDF 的父知识块"""
    __tablename__ = "plant_parent_chunks"
    
    # 使用 36 位字符串存 UUID
    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True) 
    doc_name: Mapped[str] = mapped_column(String(255), comment="手册文件名")
    section_path: Mapped[str] = mapped_column(String(500), comment="章节路径，如：第二章/病虫害防治")
    content: Mapped[str] = mapped_column(Text, comment="父块完整文本")