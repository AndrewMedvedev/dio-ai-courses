from typing import Protocol

from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page

from src.courses.application.catalog.dtos.basic import CourseVersionBasicInfoDTO
from src.courses.application.catalog.dtos.settings import AssignmentSettingsDTO, CourseSettingsDTO
from src.courses.application.catalog.repos.basic import BasicCourseRepository
from src.courses.domain.catalog.entities import CourseVersion


class CourseVersionRepository(
    BasicCourseRepository[CourseVersion, CourseVersionBasicInfoDTO], Protocol
):
    async def read_with_course_id(
        self,
        course_id: UUID,
        version_id: UUID,
    ) -> CourseVersion | None: ...

    async def list_for_course(
        self,
        course_id: UUID,
        pagination: OffsetPagination,
    ) -> Page[CourseVersion]: ...

    async def working(self, course_id: UUID) -> CourseVersion | None: ...

    async def next_number(self, course_id: UUID) -> int: ...

    async def active_count(self, course_id: UUID) -> int: ...

    async def create_version_from(
        self,
        course_id: UUID,
        source_version_id: UUID,
        changelog: str | None = None,
    ) -> UUID | None: ...

    async def get_by_id_basic_info(self, uid: UUID) -> CourseVersionBasicInfoDTO | None: ...

    async def read_course_settings(self, uid: UUID) -> CourseSettingsDTO | None: ...

    async def read_assignment_settings(self, uid: UUID) -> AssignmentSettingsDTO | None: ...
