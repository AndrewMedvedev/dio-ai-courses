from ddf.application.dtos import OffsetPagination
from pydantic import BaseModel, Field, PositiveInt


class UnreadCountOut(BaseModel):
    unread_count: int | None = 0


class NotificationStreamPagination(OffsetPagination):
    size: PositiveInt = Field(default=50, le=100, description="Размер страницы")
