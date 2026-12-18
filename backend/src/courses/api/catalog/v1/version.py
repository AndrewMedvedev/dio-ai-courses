from typing import Annotated

from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page
from fastapi import APIRouter, Depends, Query, status

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.catalog.version import (
    CreateNewVersionDep,
    DeleteVersionDep,
    GetCourseVersionAssignmentSettingsDep,
    GetCourseVersionSettingsDep,
    GetVersionDep,
    PublishVersionDep,
    UpdateAssignmentSettingsDep,
    UpdateSettingsDep,
    UpdateVersionDep,
)
from src.courses.api.dependencies.repos import (
    CourseVersionRepoDep,
    get_course_repo,
    get_course_version_repo,
)
from src.courses.api.dependencies.services import get_basic_info
from src.courses.application.catalog.dtos.basic import CourseVersionBasicInfoDTO
from src.courses.application.catalog.dtos.settings import AssignmentSettingsDTO, CourseSettingsDTO
from src.courses.application.catalog.dtos.version import CourseVersionResponse
from src.courses.domain.permissions.courses import DELETE, READ, UPDATE

router = APIRouter(prefix="/versions", tags=["Course versions"])


@router.get(
    "/courses/{uid}",
    summary="Получить версии курса",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(UPDATE, get_course_repo))],
)
async def list_course_versions(
    pagination: Annotated[OffsetPagination, Query()],
    repo: CourseVersionRepoDep,
    uid: UUID,
) -> Page[CourseVersionResponse]:
    page = await repo.list_for_course(uid, pagination)
    return page.map(CourseVersionResponse.model_validate)


@router.post(
    "/courses/{uid}",  # noqa: FAST003
    summary="Создать версию курса из опубликованной версии",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(check_access(UPDATE, get_course_repo))],
)
async def create_course_version(version: CreateNewVersionDep) -> CourseVersionResponse:
    return CourseVersionResponse.model_validate(version)


@router.get(
    "/{uid}",  # noqa: FAST003
    summary="Получить версию курса",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(READ, get_course_version_repo))],
)
async def get_course_version(version: GetVersionDep) -> CourseVersionResponse:
    return CourseVersionResponse.model_validate(version)


@router.get(
    "/{uid}/basic-info",
    summary="Получить базовую информацию версии курса",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(READ, get_course_version_repo))],
)
async def get_course_version_basic_info(
    uid: UUID,
    repo: CourseVersionRepoDep,
) -> CourseVersionBasicInfoDTO:
    return await get_basic_info(repo, uid)


@router.patch(
    "/{uid}",  # noqa: FAST003
    summary="Обновить черновик версии курса",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(UPDATE, get_course_version_repo))],
)
async def update_course_version(version: UpdateVersionDep) -> CourseVersionResponse:
    return CourseVersionResponse.model_validate(version)


@router.get(
    "/{uid}/settings",  # noqa: FAST003
    summary="Получить настройки версии курса",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(READ, get_course_version_repo))],
)
async def course_settings(settings: GetCourseVersionSettingsDep) -> CourseSettingsDTO:
    return settings


@router.get(
    "/{uid}/assignment-settings",  # noqa: FAST003
    summary="Получить настройки заданий версии курса",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(READ, get_course_version_repo))],
)
async def assignment_settings(
    settings: GetCourseVersionAssignmentSettingsDep,
) -> AssignmentSettingsDTO:
    return settings


@router.patch(
    "/{uid}/settings",  # noqa: FAST003
    summary="Обновить настройки версии курса",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(UPDATE, get_course_version_repo))],
)
async def update_course_settings(settings: UpdateSettingsDep) -> CourseSettingsDTO:
    return settings


@router.patch(
    "/{uid}/assignment-settings",  # noqa: FAST003
    summary="Обновить настройки заданий версии курса",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(UPDATE, get_course_version_repo))],
)
async def update_assignment_settings(
    settings: UpdateAssignmentSettingsDep,
) -> AssignmentSettingsDTO:
    return settings


@router.post(
    "/{uid}/publish",  # noqa: FAST003
    summary="Опубликовать версию курса",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(UPDATE, get_course_version_repo))],
)
async def publish_course_version(version: PublishVersionDep) -> CourseVersionResponse:
    return CourseVersionResponse.model_validate(version)


@router.delete(
    "/{uid}",  # noqa: FAST003
    summary="Удалить черновик версии курса",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(check_access(DELETE, get_course_version_repo))],
)
async def delete_course_version(_: DeleteVersionDep) -> None:
    return None
