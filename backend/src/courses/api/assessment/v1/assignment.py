from uuid import UUID

from fastapi import APIRouter, Depends, status

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.assessment.assignment import change_status, create
from src.courses.api.dependencies.repos import (
    AssignmentRepoDep,
    VersionRepoDep,
    get_unit_repo,
)
from src.courses.application.assessment.dtos.assignment import (
    AssignmentResponse,
    CreateAssignmentDTO,
    CreateAssignmentVersionResponse,
)
from src.courses.domain.assessment.enums import AssignmentStatus, UnitType
from src.courses.domain.permissions.courses import UPDATE
from src.shared.dependencies import DBSession

router = APIRouter(
    prefix="/assignments",
    tags=["Assignments"],
    dependencies=[Depends(check_access(UPDATE, get_unit_repo))],
)


@router.post(
    "/type/{unit_type}/unit/{uid}",
    status_code=status.HTTP_201_CREATED,
    summary="Создать черновик задания",
)
async def create_assignment(
    uid: UUID,
    unit_type: UnitType,
    dto: CreateAssignmentDTO,
    assignment_repo: AssignmentRepoDep,
    version_repo: VersionRepoDep,
    session: DBSession,
) -> CreateAssignmentVersionResponse:
    return await create(
        unit_id=uid,
        unit_type=unit_type,
        dto=dto,
        version_repo=version_repo,
        assignment_repo=assignment_repo,
        session=session,
    )


@router.patch(
    "/{assignment_id}/type/{unit_type}/unit/{uid}/publish",
    status_code=status.HTTP_200_OK,
    summary="Опубликовать задание",
)
async def publish_assignment(
    uid: UUID,
    unit_type: UnitType,
    assignment_id: UUID,
    repo: AssignmentRepoDep,
    session: DBSession,
) -> AssignmentResponse:
    assignment = await change_status(
        unit_id=uid,
        unit_type=unit_type,
        assignment_id=assignment_id,
        status=AssignmentStatus.PUBLISHED,
        repo=repo,
        session=session,
    )
    return AssignmentResponse.model_validate(assignment)


@router.delete(
    "/{assignment_id}/type/{unit_type}/unit/{uid}/archive",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Архивировать задание",
)
async def archive_assignment(
    uid: UUID,
    unit_type: UnitType,
    assignment_id: UUID,
    repo: AssignmentRepoDep,
    session: DBSession,
) -> None:
    await change_status(
        unit_id=uid,
        unit_type=unit_type,
        assignment_id=assignment_id,
        status=AssignmentStatus.ARCHIVED,
        repo=repo,
        session=session,
    )
