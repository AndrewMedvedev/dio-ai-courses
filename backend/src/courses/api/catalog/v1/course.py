from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page
from ddf.application.exceptions import NotFoundError
from ddf.domain.exceptions import InvalidStateError
from fastapi import APIRouter, Depends, status

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.repos import CourseRepoDep, CourseVersionRepoDep, get_course_repo
from src.courses.application.catalog.dtos.course import CourseResponse, CreateCourseDTO
from src.courses.application.catalog.dtos.settings import (
    CourseAvailabilityDTO,
    CourseAvailabilityUpdateDTO,
)
from src.courses.application.catalog.dtos.version import (
    CourseCreatedResponse,
    CreateCourseVersionDTO,
)
from src.courses.application.catalog.services.versioning import CourseVersioningService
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


@router.post("/search", response_model=Page[CourseResponse])
async def get_public_courses(
    repo: CourseRepoDep, pagination: OffsetPagination
) -> Page[CourseResponse]:
    page = await repo.find(pagination)
    return page.map(CourseResponse.model_validate)


@router.post("/my-courses", response_model=Page[CourseResponse])
async def get_managed_courses(
    repo: CourseRepoDep, identity: CurrentIdentity, pagination: OffsetPagination
) -> Page[CourseResponse]:
    page = await repo.find_user_courses(
        identity.id, pagination, organization_id=identity.organization_id
    )
    return page.map(CourseResponse.model_validate)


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


@router.delete(
    "/{uid}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(check_access(DELETE, get_course_repo))],
)
async def archive_course(uid: UUID, repo: CourseRepoDep, session: DBSession) -> None:
    course = await repo.lock_for_update(uid)
    if course is None:
        raise NotFoundError(f"Course {uid} not found")
    course.archive(current_datetime())
    await repo.update(course)
    await session.commit()
