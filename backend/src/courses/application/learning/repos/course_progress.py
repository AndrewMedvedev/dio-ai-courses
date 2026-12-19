from typing import Protocol

from uuid import UUID

from ddf.application.dtos import CursorPagination, Page

from src.courses.domain.learning.entities import CourseProgress

from .progress import ProgressRepository


class CourseProgressRepository(ProgressRepository[CourseProgress], Protocol):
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

    async def count_assignment_completion(
        self,
        course_version_id: UUID,
        member_id: UUID,
        *,
        practice_enabled: bool,
        tests_enabled: bool,
    ) -> tuple[int, int]: ...

    async def find_by_course(
        self,
        course_id: UUID,
        pagination: CursorPagination,
    ) -> Page[CourseProgress]: ...
