from typing import Annotated

from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page
from fastapi import APIRouter, Depends, Query, status

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.assessment.version import (
    GetStudentVersionDep,
    GetTeacherVersionDep,
)
from src.courses.api.dependencies.repos import VersionRepoDep, get_assignment_repo
from src.courses.application.assessment.dtos.version import MemberVersionResponse, VersionResponse
from src.courses.domain.permissions.assessment import READ_REVIEW

router = APIRouter(
    prefix="/assignments/{uid}/versions",
    tags=["Assignment versions"],
)


@router.get(
    "/{version_id}",  # noqa: FAST003
    summary="Получить версию задания",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(READ_REVIEW, get_assignment_repo))],
)
async def get_assignment_version(
    version: GetTeacherVersionDep,
) -> VersionResponse:
    return version


@router.get(
    "/{version_id}/member",  # noqa: FAST003
    summary="Получить актуальную версию задания для студента",
    status_code=status.HTTP_200_OK,
)
async def get_version_for_member(version: GetStudentVersionDep) -> MemberVersionResponse:
    return version


@router.get(
    "",
    summary="Получить историю версий задания",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(READ_REVIEW, get_assignment_repo))],
)
async def list_assignment_versions(
    uid: UUID,
    pagination: Annotated[OffsetPagination, Query()],
    repo: VersionRepoDep,
) -> Page[VersionResponse]:
    page = await repo.list_for_assignment(uid, pagination)
    return page.map(VersionResponse.model_validate)
