from typing import Protocol

from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page
from ddf.application.repositories import Repository

from src.courses.application.catalog.dtos.basic import CourseVersionBasicInfoDTO
from src.courses.application.catalog.dtos.course import PublicCourseFilters
from src.courses.application.catalog.dtos.settings import CourseSettingsDTO
from src.courses.application.catalog.repos.basic import CourseOwnershipRepository
from src.courses.domain.catalog.entities import Course


class CourseRepository(Repository[Course], CourseOwnershipRepository, Protocol):
    async def read_course_settings(self, course_id: UUID) -> CourseSettingsDTO | None: ...

    async def find_public_courses(
        self,
        pagination: OffsetPagination,
        filters: PublicCourseFilters | None = None,
    ) -> Page[CourseVersionBasicInfoDTO]: ...

    async def find_user_courses(
        self,
        user_id: UUID,
        pagination: OffsetPagination,
        *,
        organization_id: UUID,
    ) -> Page[CourseVersionBasicInfoDTO]: ...

    async def find_member_courses(
        self,
        user_id: UUID,
        pagination: OffsetPagination,
        *,
        organization_id: UUID,
    ) -> Page[CourseVersionBasicInfoDTO]: ...

    async def get_member_learning_program(
        self,
        *,
        member_id: UUID,
        user_id: UUID,
        course_id: UUID,
        course_version_id: UUID,
    ) -> CourseVersionBasicInfoDTO | None: ...
