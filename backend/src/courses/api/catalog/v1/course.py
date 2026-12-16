from typing import Annotated, cast

from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page
from ddf.application.exceptions import NotFoundError
from ddf.domain.exceptions import InvalidStateError
from fastapi import APIRouter, Depends, Query, status

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.repos import (
    CourseRepoDep,
    CourseVersionRepoDep,
    get_course_repo,
)
from src.courses.application.catalog.dtos.course import (
    CourseListResponse,
    CourseResponse,
    CreateCourseDTO,
    PublicCourseFilters,
    PublicCourseResponse,
)
from src.courses.application.catalog.dtos.settings import (
    CourseAvailabilityDTO,
    CourseAvailabilityUpdateDTO,
)
from src.courses.application.catalog.dtos.version import (
    CourseCreatedResponse,
    CreateCourseVersionDTO,
)
from src.courses.application.catalog.services.versioning import CourseVersioningService
from src.courses.domain.catalog.enums import DifficultyLevel
from src.courses.domain.permissions.courses import CREATE, DELETE, UPDATE
from src.iam.dependencies import require_permissions
from src.iam.dependencies.identity import CurrentIdentity
from src.shared.dependencies import DBSession
from src.shared.utils.time import current_datetime

router = APIRouter(prefix="/courses", tags=["Courses"])


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=CourseCreatedResponse,
    dependencies=[Depends(require_permissions(CREATE.code))],
)
async def create_course(
    dto: CreateCourseDTO,
    identity: CurrentIdentity,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    session: DBSession,
) -> CourseCreatedResponse:
    _, version = await CourseVersioningService(course_repo, version_repo, session).create_course(
        CreateCourseVersionDTO(
            title=dto.title,
            description=dto.description,
            difficulty=dto.difficulty,
            tags=dto.tags,
            image_url=dto.image_url,
            learning_objectives=dto.learning_objectives,
        ),
        creator_id=identity.id,
        organization_id=identity.organization_id,
    )
    return CourseCreatedResponse(
        course_id=version.course_id,
        version_id=version.id,
        version=version.version,
        version_status=version.status,
    )


@router.post("/search", response_model=Page[PublicCourseResponse])
async def get_public_courses(
    repo: CourseRepoDep,
    pagination: OffsetPagination,
    search: str | None = None,
    sort: str | None = None,
    tags: Annotated[list[str] | None, Query()] = None,
    difficulty: DifficultyLevel | None = None,
) -> Page[PublicCourseResponse]:
    filters = PublicCourseFilters(search=search, sort=sort, tags=tags, difficulty=difficulty)
    page = await repo.find(pagination, filters)
    version_ids = [cast(UUID, item.published_version_id) for item in page.items]
    metadata = await repo.read_public_version_metadata(version_ids)
    items = [
        PublicCourseResponse.model_validate(
            {
                **CourseResponse.model_validate(item).model_dump(),
                **metadata[cast(UUID, item.published_version_id)],
            }
        )
        for item in page.items
    ]
    return Page[PublicCourseResponse](items=items, meta=page.meta)


@router.post("/my-courses", response_model=Page[CourseListResponse])
async def get_managed_courses(
    repo: CourseRepoDep, identity: CurrentIdentity, pagination: OffsetPagination
) -> Page[CourseListResponse]:
    page = await repo.find_user_courses(
        identity.id, pagination, organization_id=identity.organization_id
    )
    return page


@router.get("/{uid}")
async def get_public_course(uid: UUID, repo: CourseRepoDep):
    result = await repo.get_by_id_basic_info(uid)
    if result is None:
        raise NotFoundError("Published public course not found")
    return result


@router.get(
    "/{uid}/settings",
    response_model=CourseAvailabilityDTO,
    dependencies=[Depends(check_access(UPDATE, get_course_repo))],
)
async def get_course_settings(uid: UUID, repo: CourseRepoDep) -> CourseAvailabilityDTO:
    course = await repo.read(uid)
    if course is None:
        raise NotFoundError(f"Course {uid} not found")
    return CourseAvailabilityDTO(
        visibility=course.visibility,
        enrollment_mode=course.enrollment_mode,
    )


@router.patch(
    "/{uid}/settings",
    response_model=CourseAvailabilityDTO,
    dependencies=[Depends(check_access(UPDATE, get_course_repo))],
)
async def update_course_settings(
    uid: UUID,
    dto: CourseAvailabilityUpdateDTO,
    repo: CourseRepoDep,
    session: DBSession,
) -> CourseAvailabilityDTO:
    try:
        course = await repo.lock_for_update(uid)
        if course is None:
            raise NotFoundError(f"Course {uid} not found")
        if course.archived_at is not None:
            raise InvalidStateError("Archived course settings cannot be changed")
        if dto.visibility is not None:
            course.change_visibility(dto.visibility)
        if dto.enrollment_mode is not None:
            course.change_enrollment_mode(dto.enrollment_mode)
        await repo.update(course)
        await session.commit()
        return CourseAvailabilityDTO(
            visibility=course.visibility, enrollment_mode=course.enrollment_mode
        )
    except BaseException:
        await session.rollback()
        raise


@router.delete(
    "/{uid}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(check_access(DELETE, get_course_repo))],
)
async def archive_course(uid: UUID, repo: CourseRepoDep, session: DBSession) -> None:
    try:
        course = await repo.lock_for_update(uid)
        if course is None:
            raise NotFoundError(f"Course {uid} not found")
        course.archive(current_datetime())
        await repo.update(course)
        await session.commit()
    except BaseException:
        await session.rollback()
        raise
