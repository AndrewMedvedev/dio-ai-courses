from typing import Protocol

from uuid import UUID

from src.courses.application.catalog.dtos import BasicInfoDTO, CourseBasicInfoDTO
from src.courses.application.catalog.dtos.course import AssignmentSettingsDTO, CourseSettingsDTO
from src.courses.application.catalog.repos import BasicCourseRepository
from src.courses.domain.catalog.entities import Course
from src.courses.domain.catalog.enums import CourseStatus
from src.shared.application.dtos import Page, Pagination


class CourseRepository(BasicCourseRepository[Course, CourseBasicInfoDTO], Protocol):
    async def read_course_settings(self, course_id: UUID) -> CourseSettingsDTO: ...

    async def read_assignment_settings(self, course_id: UUID) -> AssignmentSettingsDTO: ...

    async def find_user_courses(
        self, user_id: UUID, pagination: Pagination, *, organization_id: UUID
    ) -> Page[Course]: ...

    async def find_member_courses(
        self,
        user_id: UUID,
        pagination: Pagination,
        *,
        organization_id: UUID,
    ) -> Page[Course]: ...

    async def select_modules_by_id_course(self, course_id: UUID) -> list[BasicInfoDTO]:
        """Выбирает краткие данные модулей, входящих в указанный курс."""
        ...

    async def get_course_status(
        self,
        course_id: UUID,
        user_id: UUID,
    ) -> CourseStatus | None: ...

    async def find_members(
        self,
        course_id: UUID,
        pagination: Pagination,
    ) -> Page[Course]: ...
