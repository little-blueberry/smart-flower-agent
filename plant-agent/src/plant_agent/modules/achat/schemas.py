from uuid import UUID
from src.plant_agent.common.schemas import BaseSchema
from pydantic import Field

# class ChatRequest(BaseSchema):
#     thread_id: UUID
#     message: str

class ChatRequest(BaseSchema):
    thread_id: int | None = None
    session_id: int | None = None
    text: str | None = None
    image_urls: list[str] = Field(default_factory=list)
    stream: bool = True