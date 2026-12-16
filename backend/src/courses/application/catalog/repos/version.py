from typing import Protocol

from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page

from src.courses.domain.catalog.entities import CourseVersion


class CourseVersionRepository(Protocol):
    async def read(self, version_id: UUID) -> CourseVersion | None: ...

    async def read_for_course(self, course_id: UUID, version_id: UUID) -> CourseVersion | None: ...

    async def list_for_course(
        self, course_id: UUID, pagination: OffsetPagination
    ) -> Page[CourseVersion]: ...

    async def current_draft(
        self, course_id: UUID, *, lock: bool = False
    ) -> CourseVersion | None: ...

    async def working(self, course_id: UUID, *, lock: bool = False) -> CourseVersion | None: ...

    async def lock_for_update(self, course_id: UUID, version_id: UUID) -> CourseVersion | None: ...

    async def published(self, course_id: UUID) -> CourseVersion | None: ...

    async def next_number(self, course_id: UUID) -> int: ...

    async def active_count(self, course_id: UUID) -> int: ...

    async def publish_readiness(
        self,
        version_id: UUID,
        *,
        practice_enabled: bool,
        tests_enabled: bool,
    ) -> dict[str, int]: ...

    async def clone_structure(
        self,
        source_version_id: UUID,
        target_version_id: UUID,
        *,
        copy_modules: bool,
        copy_lessons: bool,
        copy_content: bool,
        copy_assignments: bool,
    ) -> None: ...

    async def create(self, version: CourseVersion) -> None: ...

    async def update(self, version: CourseVersion) -> None: ...

    async def delete_draft(self, version_id: UUID) -> None: ...
