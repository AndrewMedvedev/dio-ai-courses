from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page
from ddf.application.exceptions import NotFoundError
from fastapi import APIRouter, Depends, status

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.repos import (
    CourseRepoDep,
    CourseVersionRepoDep,
    get_course_repo,
)
from src.courses.application.catalog.dtos.settings import (
    AssignmentSettingsDTO,
    AssignmentSettingsUpdateDTO,
    CourseSettingsDTO,
    CourseSettingsUpdateDTO,
)
from src.courses.application.catalog.dtos.version import (
    CourseVersionResponse,
    CreateCourseVersionDTO,
    UpdateCourseVersionDTO,
)
from src.courses.application.catalog.services.versioning import CourseVersioningService
from src.courses.domain.permissions.courses import UPDATE
from src.iam.dependencies.identity import CurrentIdentity
from src.shared.dependencies import DBSession

router = APIRouter(prefix="/courses/{uid}/versions", tags=["Course program versions"])


def _response(version) -> CourseVersionResponse:
    return CourseVersionResponse.model_validate(version, from_attributes=True)


@router.get("", response_model=Page[CourseVersionResponse])
async def list_course_versions(
    uid: UUID,
    pagination: OffsetPagination,
    repo: CourseVersionRepoDep,
    _identity: CurrentIdentity,
    _access: None = Depends(check_access(UPDATE, get_course_repo)),
):
    page = await repo.list_for_course(uid, pagination)
    return page.map(_response)


@router.post("", response_model=CourseVersionResponse, status_code=status.HTTP_201_CREATED)
async def create_course_version(
    uid: UUID,
    dto: CreateCourseVersionDTO,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    session: DBSession,
    _identity: CurrentIdentity,
    _access: None = Depends(check_access(UPDATE, get_course_repo)),
) -> CourseVersionResponse:
    version = await CourseVersioningService(course_repo, version_repo, session).create_draft(
        uid, dto
    )
    return _response(version)


@router.get("/{version_id}", response_model=CourseVersionResponse)
async def get_course_version(
    uid: UUID,
    version_id: UUID,
    repo: CourseVersionRepoDep,
    _identity: CurrentIdentity,
    _access: None = Depends(check_access(UPDATE, get_course_repo)),
) -> CourseVersionResponse:
    version = await repo.read_for_course(uid, version_id)
    if version is None:
        raise NotFoundError(f"Course version {version_id} not found")
    return _response(version)


@router.patch("/{version_id}", response_model=CourseVersionResponse)
async def update_course_version(
    uid: UUID,
    version_id: UUID,
    dto: UpdateCourseVersionDTO,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    session: DBSession,
    _identity: CurrentIdentity,
    _access: None = Depends(check_access(UPDATE, get_course_repo)),
) -> CourseVersionResponse:
    version = await CourseVersioningService(course_repo, version_repo, session).update_draft(
        uid, version_id, dto
    )
    return _response(version)


@router.get("/{version_id}/settings", response_model=CourseSettingsDTO)
async def get_version_settings(
    uid: UUID,
    version_id: UUID,
    repo: CourseVersionRepoDep,
    _identity: CurrentIdentity,
    _access: None = Depends(check_access(UPDATE, get_course_repo)),
) -> CourseSettingsDTO:
    version = await repo.read_for_course(uid, version_id)
    if version is None:
        raise NotFoundError(f"Course version {version_id} not found")
    return CourseSettingsDTO.model_validate(version.course_settings)


@router.patch("/{version_id}/settings", response_model=CourseSettingsDTO)
async def patch_version_settings(
    uid: UUID,
    version_id: UUID,
    dto: CourseSettingsUpdateDTO,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    session: DBSession,
    _identity: CurrentIdentity,
    _access: None = Depends(check_access(UPDATE, get_course_repo)),
) -> CourseSettingsDTO:
    version = await version_repo.read_for_course(uid, version_id)
    if version is None:
        raise NotFoundError(f"Course version {version_id} not found")
    current = CourseSettingsDTO.model_validate(version.course_settings)
    merged = current.model_dump() | dto.model_dump(exclude_unset=True)
    updated = await CourseVersioningService(course_repo, version_repo, session).update_draft(
        uid, version_id, UpdateCourseVersionDTO(course_settings=merged)
    )
    return CourseSettingsDTO.model_validate(updated.course_settings)


@router.get("/{version_id}/assignment-settings", response_model=AssignmentSettingsDTO)
async def get_version_assignment_settings(
    uid: UUID,
    version_id: UUID,
    repo: CourseVersionRepoDep,
    _identity: CurrentIdentity,
    _access: None = Depends(check_access(UPDATE, get_course_repo)),
) -> AssignmentSettingsDTO:
    version = await repo.read_for_course(uid, version_id)
    if version is None:
        raise NotFoundError(f"Course version {version_id} not found")
    return AssignmentSettingsDTO.model_validate(version.assignment_settings)


@router.patch("/{version_id}/assignment-settings", response_model=AssignmentSettingsDTO)
async def patch_version_assignment_settings(
    uid: UUID,
    version_id: UUID,
    dto: AssignmentSettingsUpdateDTO,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    session: DBSession,
    _identity: CurrentIdentity,
    _access: None = Depends(check_access(UPDATE, get_course_repo)),
) -> AssignmentSettingsDTO:
    version = await version_repo.read_for_course(uid, version_id)
    if version is None:
        raise NotFoundError(f"Course version {version_id} not found")
    current = AssignmentSettingsDTO.model_validate(version.assignment_settings)
    merged = current.model_dump() | dto.model_dump(exclude_unset=True)
    updated = await CourseVersioningService(course_repo, version_repo, session).update_draft(
        uid, version_id, UpdateCourseVersionDTO(assignment_settings=merged)
    )
    return AssignmentSettingsDTO.model_validate(updated.assignment_settings)


@router.post("/{version_id}/publish", response_model=CourseVersionResponse)
async def publish_course_version(
    uid: UUID,
    version_id: UUID,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    session: DBSession,
    _identity: CurrentIdentity,
    _access: None = Depends(check_access(UPDATE, get_course_repo)),
) -> CourseVersionResponse:
    version = await CourseVersioningService(course_repo, version_repo, session).publish(
        uid, version_id
    )
    return _response(version)


@router.delete("/{version_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_course_version(
    uid: UUID,
    version_id: UUID,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    session: DBSession,
    _identity: CurrentIdentity,
    _access: None = Depends(check_access(UPDATE, get_course_repo)),
) -> None:
    await CourseVersioningService(course_repo, version_repo, session).delete_draft(uid, version_id)
