from typing import Protocol

from uuid import UUID

from ddf.application.repositories import Repository

from src.courses.domain.assessment.entities import Assignment
from src.courses.domain.assessment.enums import AssignmentType


class AssignmentRepository(Repository[Assignment], Protocol):
    async def lock_for_update(self, assignment_id: UUID) -> Assignment | None: ...

    async def list_ids_for_unit(
        self,
        unit_id: UUID,
        course_id: UUID,
        course_version_id: UUID,
        unit_type: UnitType,
        assignment_type: AssignmentType,
    ) -> list[UUID]: ...
