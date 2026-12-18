from typing import Protocol

from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page
from ddf.application.repositories import Repository

from src.courses.domain.assessment.entities import Assignment
from src.courses.domain.assessment.enums import AssignmentType, UnitType


class AssignmentRepository(Repository[Assignment], Protocol):
    async def read_course_ownership(
        self,
        uid: UUID,
    ) -> tuple[UUID, UUID, UUID] | None: ...

    async def read_course_organization_id(
        self,
        uid: UUID,
    ) -> UUID | None: ...

    async def copy_assessments(
        self,
        source_version_id: UUID,
        target_version_id: UUID,
    ) -> None: ...

    async def list_ids_for_unit(
        self,
        unit_id: UUID,
        unit_type: UnitType,
        assignment_type: AssignmentType,
    ) -> list[UUID]: ...

    async def list_for_unit(
        self, unit_id: UUID, unit_type: UnitType, pagination: OffsetPagination
    ) -> Page[Assignment]: ...
