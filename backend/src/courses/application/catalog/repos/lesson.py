from typing import Any, Protocol

from collections.abc import Sequence
from uuid import UUID

from src.courses.application.catalog.dtos import LessonBasicInfoDTO
from src.courses.application.catalog.dtos.position import RelativePosition
from src.courses.application.catalog.positioning import RankedEntity
from src.courses.application.catalog.repos import BasicCourseRepository
from src.courses.domain.catalog.entities import Lesson


class LessonRepository(
    BasicCourseRepository[Lesson, LessonBasicInfoDTO],
    Protocol,
):
    async def get_content_blocks_by_id(self, lesson_id: UUID) -> list[dict[str, Any]] | None:
        """Получает контент-блоки урока для отображения или редактирования."""

    async def has_delete_dependencies(self, lesson_id: UUID) -> bool: ...

    async def read_active(self, lesson_id: UUID) -> Lesson | None: ...

    async def list_positions(self, module_id: UUID) -> Sequence[RankedEntity]: ...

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

    async def read_lesson_position(
        self,
        course_version_id: UUID,
        lesson_id: UUID,
    ) -> tuple[UUID, UUID | None] | None: ...
