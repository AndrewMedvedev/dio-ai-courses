from typing import Protocol

from uuid import UUID

from src.courses.domain.learning.entities import LessonProgress

from .progress import ProgressRepository


class LessonProgressRepository(ProgressRepository[LessonProgress], Protocol):
    async def read_with_lesson_and_member(
        self,
        lesson_id: UUID,
        member_id: UUID,
    ) -> LessonProgress | None: ...
