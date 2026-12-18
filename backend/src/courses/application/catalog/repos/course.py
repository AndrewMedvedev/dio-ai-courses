from typing import Protocol

from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page

from src.courses.application.catalog.dtos import BasicInfoDTO, CourseVersionBasicInfoDTO
from src.courses.application.catalog.dtos.basic import StudentLearningProgramDTO
from src.courses.application.catalog.dtos.course import (
    CourseListResponse,
    PublicCourseFilters,
    PublicCourseResponse,
)
from src.courses.application.catalog.dtos.settings import CourseSettingsDTO
from src.courses.application.catalog.repos import BasicCourseRepository
from src.courses.domain.catalog.entities import Course


class CourseRepository(BasicCourseRepository[Course, CourseVersionBasicInfoDTO], Protocol):
    async def read_course_settings(self, course_id: UUID) -> CourseSettingsDTO: ...

    async def find_public_courses(
        self,
        pagination: OffsetPagination,
        filters: PublicCourseFilters | None = None,
    ) -> Page[PublicCourseResponse]: ...

    async def find_user_courses(
        self,
        user_id: UUID,
        pagination: OffsetPagination,
        *,
        organization_id: UUID,
    ) -> Page[CourseListResponse]: ...

    async def find_member_courses(
        self,
        user_id: UUID,
        pagination: OffsetPagination,
        *,
        organization_id: UUID,
    ) -> Page[CourseListResponse]: ...

    async def select_modules_by_id_course(self, course_id: UUID) -> list[BasicInfoDTO]:
        """Выбирает краткие данные модулей, входящих в указанный курс."""
        ...

    async def read_course_ownership(self, uid: UUID) -> tuple[UUID, UUID, UUID | None] | None: ...

    async def get_student_learning_program(
        self,
        *,
        member_id: UUID,
        user_id: UUID,
        course_id: UUID,
        course_version_id: UUID,
    ) -> StudentLearningProgramDTO | None: ...

    async def find_members(
        self,
        course_id: UUID,
        pagination: OffsetPagination,
    ) -> Page[Course]: ...
