from fastapi import APIRouter, Depends

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.assessment.version import GetVersionDep
from src.courses.api.dependencies.repos import get_course_repo
from src.courses.application.assessment.dtos.version import VersionResponse
from src.courses.domain.permissions.courses import READ

router = APIRouter(
    prefix="/courses/{uid}/versions",
    tags=["Versions"],
    dependencies=[Depends(check_access(READ, get_course_repo))],
)


@router.get("/{version_id}", summary="Получить версию задания")  # noqa: FAST003
async def get_version(version: GetVersionDep) -> VersionResponse:
    return version
