from typing import Annotated

from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page
from fastapi import APIRouter, Depends, Query, status

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.assessment.assignment import (
    ArchiveAssignmentDep,
    CreateAssignmentDep,
    CreateRevisionDep,
    DeleteAssignmentDep,
    GetAssignmentDep,
    PublishAssignmentDep,
)
from src.courses.api.dependencies.repos import (
    AssignmentRepoDep,
    get_assignment_repo,
    get_unit_repo,
)
from src.courses.application.assessment.dtos.assignment import (
    AssignmentResponse,
    CreateAssignmentVersionResponse,
)
from src.courses.application.assessment.dtos.version import VersionResponse
from src.courses.domain.assessment.enums import UnitType
from src.courses.domain.permissions.courses import UPDATE

router = APIRouter(
    prefix="/assignments",
    tags=["Assignments"],
)

manage = [Depends(check_access(UPDATE, get_assignment_repo))]


@router.post(
    "/unit/{unit_type}/{uid}",  # noqa: FAST003
    summary="Создать задание",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(check_access(UPDATE, get_unit_repo))],
)
async def create_assignment(
    result: CreateAssignmentDep,
) -> CreateAssignmentVersionResponse:
    return result


@router.post(
    "/{uid}/versions",  # noqa: FAST003
    summary="Создать новую версию задания",
    status_code=status.HTTP_201_CREATED,
    dependencies=manage,
)
async def create_assignment_revision(
    version: CreateRevisionDep,
) -> VersionResponse:
    return version


@router.post(
    "/{uid}/publish",  # noqa: FAST003
    summary="Опубликовать задание",
    status_code=status.HTTP_200_OK,
    dependencies=manage,
)
async def publish_assignment(assignment: PublishAssignmentDep) -> AssignmentResponse:
    return AssignmentResponse.model_validate(assignment)


@router.post(
    "/{uid}/archive",  # noqa: FAST003
    summary="Архивировать задание",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=manage,
)
async def archive_assignment(_: ArchiveAssignmentDep) -> None:
    return None


@router.get(
    "/unit/{unit_type}/{uid}",
    summary="Получить задания учебного материала",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(UPDATE, get_unit_repo))],
)
async def list_assignments(
    uid: UUID,
    unit_type: UnitType,
    pagination: Annotated[OffsetPagination, Query()],
    repo: AssignmentRepoDep,
) -> Page[AssignmentResponse]:
    page = await repo.list_for_unit(uid, unit_type, pagination)
    return page.map(AssignmentResponse.model_validate)


@router.get(
    "/{uid}",  # noqa: FAST003
    summary="Получить задание",
    status_code=status.HTTP_200_OK,
    dependencies=manage,
)
async def get_assignment(assignment: GetAssignmentDep) -> AssignmentResponse:
    return AssignmentResponse.model_validate(assignment)


@router.delete(
    "/{uid}",  # noqa: FAST003
    summary="Удалить черновик задания",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=manage,
)
async def delete_assignment(_: DeleteAssignmentDep) -> None:
    return None
