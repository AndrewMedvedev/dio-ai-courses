from typing import Annotated

from datetime import UTC, datetime

from ddf.application.dtos import OffsetPagination, Page
from ddf.domain.utils import apply_changes
from fastapi import APIRouter, Depends, Query, status

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.catalog.course import (
    CreateCourseVersionDep,
    GetAvailabilityDep,
    GetCourseDep,
    UpdateAvailabilityDep,
)
from src.courses.api.dependencies.repos import CourseRepoDep, get_course_repo
from src.courses.application.catalog.dtos.basic import CourseVersionBasicInfoDTO
from src.courses.application.catalog.dtos.course import (
    CourseCreateResponse,
    PublicCourseFilters,
)
from src.courses.application.catalog.dtos.settings import (
    CourseAvailabilityDTO,
)
from src.courses.domain.catalog.enums import DifficultyLevel
from src.courses.domain.permissions.courses import CREATE, DELETE, READ, UPDATE
from src.iam.dependencies import require_permissions
from src.iam.dependencies.identity import CurrentIdentity
from src.shared.dependencies import DBSession

router = APIRouter(prefix="/courses", tags=["Courses"])


@router.post(
    "",
    summary="Создать курс",
    description="Создаёт курс и первую версию с настройками по умолчанию.",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permissions(CREATE.code))],
)
async def create_course(result: CreateCourseVersionDep) -> CourseCreateResponse:
    return result


@router.post(
    "/search",
    summary="Получить список курсов",
    description="Возвращает постраничный список опубликованных публичных курсов.",
    status_code=status.HTTP_200_OK,
)
async def get_course_with_pagination(
    repo: CourseRepoDep,
    pagination: OffsetPagination,
    search: str | None = None,
    sort: str | None = None,
    tags: Annotated[list[str] | None, Query()] = None,
    difficulty: DifficultyLevel | None = None,
) -> Page[CourseVersionBasicInfoDTO]:
    filters = PublicCourseFilters(search=search, sort=sort, tags=tags, difficulty=difficulty)
    return await repo.find_public_courses(pagination, filters)


@router.post(
    "/my-courses",
    summary="Получить мои курсы",
    description="Курсы текущего пользователя в выбранной организации.",
    status_code=status.HTTP_200_OK,
)
async def get_user_courses(
    repo: CourseRepoDep,
    identity: CurrentIdentity,
    pagination: OffsetPagination,
) -> Page[CourseVersionBasicInfoDTO]:
    return await repo.find_user_courses(
        identity.id,
        pagination,
        organization_id=identity.organization_id,
    )


manage = [Depends(check_access(UPDATE, get_course_repo))]


@router.get(
    "/{uid}/settings",  # noqa: FAST003
    summary="Получить настройки доступности курса",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(READ, get_course_repo))],
)
async def get_course_settings(
    settings: GetAvailabilityDep,
) -> CourseAvailabilityDTO:
    return settings


@router.patch(
    "/{uid}/settings",  # noqa: FAST003
    summary="Обновить настройки доступности курса",
    status_code=status.HTTP_200_OK,
    dependencies=manage,
)
async def update_course_settings(
    settings: UpdateAvailabilityDep,
) -> CourseAvailabilityDTO:
    return settings


@router.delete(
    "/{uid}",  # noqa: FAST003
    summary="Удалить курс",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(check_access(DELETE, get_course_repo))],
)
async def delete_course(course: GetCourseDep, repo: CourseRepoDep, session: DBSession) -> None:
    apply_changes(course, deleted_at=datetime.now(UTC))
    await repo.update(course)
    await session.commit()
