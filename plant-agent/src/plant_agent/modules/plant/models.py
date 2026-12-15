from datetime import datetime
from sqlalchemy import String,  Boolean, func, text , Index , ForeignKey ,  Integer , BigInteger , Text , JSON , UniqueConstraint , SmallInteger , DateTime , CHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship
from src.plant_agent.common.models import Base , CreateAtMixin , UpdateAtMixin
from sqlalchemy.orm import backref

# 植物详情表
class Plant(Base , CreateAtMixin , UpdateAtMixin):
    __tablename__ = "plants"
    __table_args__ = (
        Index("idx_plants_category", "category_id", "status", "id"),
        Index("idx_plants_indoor", "is_indoor", "status"),
        Index("idx_plants_name", "name"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "comment": "植物主表"},
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    category_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("plant_categories.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False, comment="植物中文名")
    alias: Mapped[str | None] = mapped_column(String(200), nullable=True, comment="别名，逗号分隔")
    latin_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    cover_image: Mapped[str] = mapped_column(String(500), nullable=False, comment="封面图")
    gallery: Mapped[list | None] = mapped_column(JSON, nullable=True, comment="相册数组")
    is_indoor: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1"), comment="是否适合家养"
    )
    difficulty: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default=text("1"))
    light_requirement: Mapped[str | None] = mapped_column(String(100), nullable=True)
    water_requirement: Mapped[str | None] = mapped_column(String(100), nullable=True)
    temperature_range: Mapped[str | None] = mapped_column(String(50), nullable=True)
    humidity: Mapped[str | None] = mapped_column(String(50), nullable=True)
    soil: Mapped[str | None] = mapped_column(String(150), nullable=True)
    fertilizer: Mapped[str | None] = mapped_column(String(150), nullable=True)
    toxicity: Mapped[str | None] = mapped_column(String(200), nullable=True)
    air_purifying: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("0")
    )
    summary: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True, comment="详细介绍")
    care_calendar: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    tags: Mapped[list | None] = mapped_column(JSON, nullable=True)
    view_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    favorite_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    status: Mapped[int] = mapped_column("status",Integer, nullable=False, default=1, server_default=text("1"))
    index_status: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0"),
        comment="0未索引 1已索引 2失败"
    )

    category = relationship("PlantCategory", back_populates="plants")
    chunks = relationship(
        "PlantDocumentChunk", back_populates="plant", cascade="all, delete-orphan"
    )


# 植物分类表
class PlantCategory(Base , CreateAtMixin , UpdateAtMixin):
    __tablename__ = "plant_categories"
    __table_args__ = (
        Index("idx_categories_parent_sort", "parent_id", "sort_order"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "comment": "植物分类表"},
    )
    
    id: Mapped[int] = mapped_column(BigInteger,primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, comment="分类名")
    slug: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, comment="英文标识")
    """
    parent_id: 是自己关联自己：
       这叫“自关联”，是为了实现植物的多级分类（比如：大分类是“室内植物”，它的子分类是“多肉植物”，再往下是“仙人掌科”），
       为了把子分类挂载在父分类下面，就必须让这张表的外键关联它自己的主键。
    """
    parent_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("plant_categories.id", ondelete="RESTRICT"), nullable=True
    )
    icon: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    plant_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("1"))

    plants = relationship("Plant", back_populates="category")
    children = relationship("PlantCategory", backref=backref("parent", remote_side=[id]))


# 植物切片元数据   元数据 - 存储切片后的信息 ：例如植物id，切片id，切片的文本内容，切片后对应的向量库中的id
class PlantDocumentChunk(Base, CreateAtMixin , UpdateAtMixin):
    __tablename__ = "plant_document_chunks"
    __table_args__ = (
        UniqueConstraint("vector_id", name="uk_chunks_vector_id"),
        UniqueConstraint("plant_id", "chunk_index", "embedding_model", name="uk_chunks_plant_index"),
        Index("idx_chunks_plant", "plant_id", "is_active"),
        Index("idx_chunks_sync", "sync_status", "is_active"),
        Index("idx_chunks_category_type", "category_id", "chunk_type"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "comment": "植物知识切片元数据表"},
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    plant_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("plants.id", ondelete="CASCADE"), nullable=False
    )
    category_id: Mapped[int] = mapped_column(BigInteger, nullable=False, comment="冗余分类ID")
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    chunk_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="general", comment="general/care/disease/faq/safety"
    )
    content: Mapped[str] = mapped_column(Text, nullable=False, comment="切片正文")
    content_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False, comment="sha256")
    char_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    token_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    collection_name: Mapped[str] = mapped_column(
        String(64), nullable=False, default="plant_knowledge"
    )
    vector_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True, comment="Chroma 文档主键"
    )
    embedding_model: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding_dim: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1024)
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    sync_status: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0"),
        comment="0待同步 1已同步 2失败"
    )
    synced_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    error_msg: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1")
    )

    plant = relationship("Plant", back_populates="chunks")