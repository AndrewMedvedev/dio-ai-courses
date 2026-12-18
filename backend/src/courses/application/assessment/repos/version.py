from typing import Protocol

from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page
from ddf.application.repositories import Repository

from src.courses.domain.assessment.entities import AssignmentVersion


class VersionRepository(Repository[AssignmentVersion], Protocol):
    async def read_with_assignment_id(
        self,
        assignment_id: UUID,
        version_id: UUID,
    ) -> AssignmentVersion | None: ...

    async def read_latest_version(self, assignment_id: UUID) -> AssignmentVersion | None: ...

    async def next_number(self, assignment_id: UUID) -> int: ...

    async def read_for_course(
        self,
        version_id: UUID,
        course_id: UUID,
    ) -> AssignmentVersion | None: ...

    async def list_for_assignment(
        self, assignment_id: UUID, pagination: OffsetPagination
    ) -> Page[AssignmentVersion]: ...
