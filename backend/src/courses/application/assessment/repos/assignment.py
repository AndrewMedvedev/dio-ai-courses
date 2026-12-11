from typing import Protocol

from uuid import UUID

from ddf.application.repositories import Repository

from src.courses.domain.assessment.entities import Assignment
from src.courses.domain.assessment.enums import AssignmentType


class AssignmentRepository(Repository[Assignment], Protocol):
    async def list_ids_for_unit(
        self,
        unit_id: UUID,
        course_version: int,
        assignment_type: AssignmentType,
    ) -> list[UUID]: ...
