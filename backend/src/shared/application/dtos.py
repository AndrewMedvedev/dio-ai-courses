from typing import Literal

from dataclasses import dataclass
from datetime import datetime

from pydantic import BaseModel, Field


@dataclass(frozen=True)
class TimeRangeFilters:
    """Фильтр по временным промежуткам."""

    created_after: datetime | None = None
    created_before: datetime | None = None


class BaseQueryParamFilters(BaseModel):
    """Базовая схема для query param фильтров."""

    op: Literal["and", "or"] = Field("and", description="логический оператор для связи фильтров.")
    sort: str | None = Field(
        None,
        description="Поле и направление сортировки.",
        examples=["created_at:desc", "-id"],
    )
    search: str | None = Field(None, description="Полнотекстовый поиск.")
