from typing import Protocol

from uuid import UUID

from ddf.application.repositories import Repository

from src.courses.domain.assessment.entities import AssignmentVersion


class VersionRepository(Repository[AssignmentVersion], Protocol):
    async def read_with_assignment_id(
        self,
        assignment_id: UUID,
        version_id: UUID,
    ) -> AssignmentVersion | None: ...

    async def read_at_course_version(
        self,
        assignment_id: UUID,
        course_version: int,
    ) -> AssignmentVersion | None: ...

    async def read_for_course(
        self,
        version_id: UUID,
        course_id: UUID,
    ) -> AssignmentVersion | None: ...
