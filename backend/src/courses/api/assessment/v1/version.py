from fastapi import APIRouter, Depends

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.assessment.version import GetVersionDep
from src.courses.api.dependencies.repos import get_course_repo
from src.courses.application.assessment.dtos.version import MemberVersionResponse, VersionResponse
from src.courses.domain.permissions.assessment import READ_REVIEW
from src.courses.domain.permissions.courses import READ

router = APIRouter(
    prefix="/courses/{uid}/versions",
    tags=["Versions"],
)


@router.get(
    "/{version_id}/member",  # noqa: FAST003
    summary="Получить версию задания для студента",
    dependencies=[Depends(check_access(READ, get_course_repo))],
)
async def get_version_for_member(version: GetVersionDep) -> MemberVersionResponse:
    return MemberVersionResponse.model_validate(version)


@router.get(
    "/{version_id}",  # noqa: FAST003
    summary="Получить версию задания для учителя",
    dependencies=[Depends(check_access(READ_REVIEW, get_course_repo))],
)
async def get_version_for_teacher(version: GetVersionDep) -> VersionResponse:
    return version
