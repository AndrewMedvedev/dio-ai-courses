from uuid import UUID

from ddf.application.utils import get_or_raise_not_found
from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.application.assessment.dtos.assignment import (
    AssignmentResponse,
    CreateAssignmentDTO,
    CreateAssignmentVersionResponse,
)
from src.courses.application.assessment.dtos.version import VersionResponse
from src.courses.application.assessment.repos.assignment import AssignmentRepository
from src.courses.application.assessment.repos.version import VersionRepository
from src.courses.domain.assessment.entities import Assignment, AssignmentVersion
from src.courses.domain.assessment.enums import AssignmentSource, AssignmentStatus, UnitType


async def create(
    unit_id: UUID,
    unit_type: UnitType,
    dto: CreateAssignmentDTO,
    version_repo: VersionRepository,
    assignment_repo: AssignmentRepository,
    session: AsyncSession,
) -> CreateAssignmentVersionResponse:
    assignment = Assignment(
        type=dto.type,
        source=AssignmentSource.TEACHER,
        status=AssignmentStatus.DRAFT,
        unit_type=unit_type,
        unit_id=unit_id,
    )
    version = AssignmentVersion(
        assignment_id=assignment.id,
        version=dto.version,
        title=dto.title,
        description=dto.description,
        content=dto.content.model_dump(mode="json"),
        rules=dto.rules.model_dump(mode="json"),
    )
    await assignment_repo.create(assignment)
    await version_repo.create(version)
    await session.commit()
    return CreateAssignmentVersionResponse(
        assignment=AssignmentResponse.model_validate(assignment),
        version=VersionResponse.model_validate(version),
    )


async def change_status(
    unit_id: UUID,
    unit_type: UnitType,
    assignment_id: UUID,
    status: AssignmentStatus,
    repo: AssignmentRepository,
    session: AsyncSession,
) -> Assignment:
    assignment = await get_or_raise_not_found(repo.read, assignment_id, Assignment)  # pyright: ignore[reportArgumentType]
    if assignment.unit_type != unit_type or assignment.unit_id != unit_id:
        raise ValueError("Assignment does not belong to the unit specified in the URL.")
    assignment.change_status(status)
    await repo.update(assignment)
    await session.commit()
    return assignment
