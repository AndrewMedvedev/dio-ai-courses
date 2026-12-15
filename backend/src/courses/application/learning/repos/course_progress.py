from typing import Protocol

from uuid import UUID

from ddf.application.dtos import CursorPagination, Page

from src.courses.domain.learning.entities import CourseProgress

from .progress import ProgressRepository


class CourseProgressRepository(ProgressRepository[CourseProgress], Protocol):
    async def get_by_member(
        self,
        member_id: UUID,
        resource_id: UUID,
        *,
        lock: bool = False,
    ) -> CourseProgress | None: ...
    async def count_lesson_completion(
        self,
        course_version_id: UUID,
        course_progress_id: UUID,
        *,
        practice_enabled: bool,
        tests_enabled: bool,
    ) -> tuple[int, int]:
        """Возвращает количество завершённых и общее количество уроков курса."""
        ...

    async def find_by_course(
        self,
        course_id: UUID,
        pagination: CursorPagination,
    ) -> Page[CourseProgress]: ...
