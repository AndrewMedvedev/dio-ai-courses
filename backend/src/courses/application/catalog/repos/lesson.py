from typing import Any, Protocol

from uuid import UUID

from src.courses.application.catalog.dtos import LessonBasicInfoDTO
from src.courses.application.catalog.dtos.position import RelativePosition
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

    async def has_delete_dependencies(self, lesson_id: UUID) -> bool: ...

    async def read_active_for_update(self, lesson_id: UUID) -> Lesson | None: ...

    async def find_rank_bounds(
        self,
        module_id: UUID,
        *,
        before_id: UUID | None = None,
        after_id: UUID | None = None,
        exclude_id: UUID | None = None,
    ) -> tuple[str | None, str | None]: ...

    async def copy_to_draft(
        self,
        source_lesson_id: UUID,
        target_module_id: UUID,
        target_version_id: UUID,
        *,
        position: RelativePosition,
        copy_content: bool,
        copy_assignments: bool,
    ) -> Lesson: ...

    async def read_previous_lesson_id(
        self,
        course_version_id: UUID,
        lesson_id: UUID,
    ) -> UUID | None: ...
