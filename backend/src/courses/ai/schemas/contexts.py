from __future__ import annotations

from uuid import UUID, uuid7

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.application.catalog.dtos import RelativePosition
from src.courses.infra.services.client import SrvCourseClient


class RuntimeContext(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)
    client: SrvCourseClient = Field(description="Клиент сервиса генерации.")
    db_session: AsyncSession = Field(description="Сессия БД текущей операции.")


class CourseContext(BaseModel):
    """Контекст курса"""

    course_version_id: UUID = Field(
        default_factory=uuid7, description="Версия курса для поиска и генерации."
    )
    organization_id: UUID = Field(description="Организация текущего пользователя.")


class Context(CourseContext):
    """Контекст для работы с  курсом"""

    user_id: UUID = Field(description="Пользователь, запросивший операцию.")
    prompt: str = Field(description="Исходный запрос пользователя.")


class GenerationContext(Context):
    position: RelativePosition = Field(
        default_factory=RelativePosition,
        description="Положение нового элемента среди соседних.",
    )
    module_id: UUID | None = Field(
        default=None, description="Модуль для создания отдельного урока."
    )


class GenerationToolState(RuntimeContext):
    chat_id: UUID = Field(description="Чат, в котором согласован запуск генерации.")
    task_id: str | None = Field(
        default=None,
        min_length=1,
        description="ID поставленной в очередь задачи или null до запуска.",
    )
