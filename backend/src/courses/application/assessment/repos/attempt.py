from typing import Protocol

from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page
from ddf.application.repositories import Repository

from src.courses.application.assessment.dtos.attempt import (
    MyAttemptHistory,
    ReadAttemptBasicInfoDTO,
)
from src.courses.domain.assessment.entities import AssignmentAttempt
from src.courses.domain.assessment.enums import AssignmentType, UnitType


class AttemptRepository(Repository[AssignmentAttempt], Protocol):
    async def read_in_progress_attempt(
        self,
        member_id: UUID,
        unit_id: UUID,
        *,
        assignment_type: AssignmentType,
        course_version: int,
    ) -> AssignmentAttempt | None: ...

    async def read_for_lock(self, attempt_id: UUID) -> AssignmentAttempt | None: ...

    async def read_scoped(
        self,
        attempt_id: UUID,
        assignment_id: UUID,
        course_id: UUID,
        *,
        member_id: UUID | None = None,
        lock: bool = False,
    ) -> AssignmentAttempt | None: ...

    async def lock_student(self, course_id: UUID, member_id: UUID, user_id: UUID) -> bool: ...

    async def read_last_for_version(
        self,
        assignment_id: UUID,
        version_id: UUID,
        member_id: UUID,
    ) -> AssignmentAttempt | None: ...

    async def read_course_attempts(
        self,
        course_id: UUID,
        pagination: OffsetPagination,
        *,
        needs_review: bool | None = None,
    ) -> Page[ReadAttemptBasicInfoDTO]: ...

    async def read_member_unit_attempts(
        self,
        *,
        course_id: UUID,
        member_id: UUID,
        unit_id: UUID,
        unit_type: UnitType,
        assignment_type: AssignmentType,
        pagination: OffsetPagination,
    ) -> Page[MyAttemptHistory]: ...
