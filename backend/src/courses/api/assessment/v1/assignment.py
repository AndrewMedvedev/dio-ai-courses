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
from src.courses.domain.assessment.enums import AssignmentStatus
from src.courses.domain.permissions.courses import UPDATE
from src.shared.dependencies import DBSession

router = APIRouter(
    prefix="/assignments",
    tags=["Assignments"],
    dependencies=[Depends(check_access(UPDATE, get_unit_repo))],
)


@router.post(
    "/type/{unit_type}/unit/{uid}",  # noqa: FAST003
    status_code=status.HTTP_201_CREATED,
    summary="Создать черновик задания",
)
async def create_assignment(
    dto: CreateAssignmentDTO,
    assignment_repo: AssignmentRepoDep,
    version_repo: VersionRepoDep,
    session: DBSession,
) -> CreateAssignmentVersionResponse:
    return await create(
        dto=dto,
        version_repo=version_repo,
        assignment_repo=assignment_repo,
        session=session,
    )


@router.patch(
    "/{assignment_id}/type/{unit_type}/unit/{uid}/publish",  # noqa: FAST003
    status_code=status.HTTP_200_OK,
    summary="Опубликовать задание",
)
async def publish_assignment(
    assignment_id: UUID,
    repo: AssignmentRepoDep,
    session: DBSession,
) -> AssignmentResponse:
    assignment = await change_status(
        assignment_id=assignment_id,
        status=AssignmentStatus.PUBLISHED,
        repo=repo,
        session=session,
    )
    return AssignmentResponse.model_validate(assignment)


@router.delete(
    "/{assignment_id}/type/{unit_type}/unit/{uid}/archive",  # noqa: FAST003
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Архивировать задание",
)
async def archive_assignment(
    assignment_id: UUID,
    repo: AssignmentRepoDep,
    session: DBSession,
) -> None:
    await change_status(
        assignment_id=assignment_id,
        status=AssignmentStatus.ARCHIVED,
        repo=repo,
        session=session,
    )
