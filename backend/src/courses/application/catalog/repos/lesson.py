from typing import Any, Protocol

from uuid import UUID

from src.courses.application.catalog.dtos import LessonBasicInfoDTO
from src.courses.application.catalog.repos import BasicCourseRepository
from src.courses.domain.catalog.entities import Lesson


class LessonRepository(
    BasicCourseRepository[Lesson, LessonBasicInfoDTO],
    Protocol,
):
    async def get_content_blocks_by_id(self, lesson_id: UUID) -> list[dict[str, Any]] | None:
        """Получает контент-блоки урока для отображения или редактирования."""

    async def lock_modules(
        self,
        module_ids: set[UUID],
    ) -> None: ...

    async def find_rank_bounds(
        self,
        module_id: UUID,
        *,
        before_id: UUID | None = None,
        after_id: UUID | None = None,
        exclude_id: UUID | None = None,
    ) -> tuple[str | None, str | None]: ...

    async def read_previous_lesson_id(
        self,
        course_version_id: UUID,
        lesson_id: UUID,
    ) -> UUID | None: ...
