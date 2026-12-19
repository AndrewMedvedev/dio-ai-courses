from typing import Annotated

from datetime import UTC, datetime
from uuid import UUID

from ddf.application.exceptions import NotFoundError
from ddf.application.utils import get_or_raise_not_found
from ddf.domain.exceptions import InvalidStateError
from ddf.domain.utils import apply_changes
from fastapi import Depends

from src.courses.api.dependencies.repos import (
    AssignmentRepoDep,
    CourseRepoDep,
    CourseVersionRepoDep,
)
from src.courses.application.catalog.dtos.settings import (
    AssignmentSettingsDTO,
    AssignmentSettingsUpdateDTO,
    CourseSettingsDTO,
    CourseSettingsUpdateDTO,
)
from src.courses.application.catalog.dtos.version import (
    CreateNewVersionDTO,
    UpdateCourseVersionDTO,
)
from src.courses.domain.catalog.entities import CourseVersion
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.shared.dependencies import DBSession


async def get_version(uid: UUID, repo: CourseVersionRepoDep) -> CourseVersion:
    return await get_or_raise_not_found(repo.read, uid, CourseVersion)


GetVersionDep = Annotated[CourseVersion, Depends(get_version)]


async def get_draft(version: GetVersionDep) -> CourseVersion:
    if version.status is not CourseVersionStatus.DRAFT:
        raise InvalidStateError("Only draft versions can be edited")
    return version


GetDraftDep = Annotated[CourseVersion, Depends(get_draft)]


async def create_version(
    uid: UUID,
    dto: CreateNewVersionDTO,
    repo: CourseVersionRepoDep,
    assignment_repo: AssignmentRepoDep,
    session: DBSession,
) -> CourseVersion:
    version_id = await repo.create_version_from(
        uid,
        dto.source_version_id,
        dto.changelog,
    )

    if version_id is None:
        if await repo.read_course_organization_id(dto.source_version_id) is None:
            raise NotFoundError("Source course version not available")
        source = await repo.read_with_course_id(uid, dto.source_version_id)
        if source is None or source.status not in (
            CourseVersionStatus.PUBLISHED,
            CourseVersionStatus.ARCHIVED,
        ):
            raise NotFoundError("Source course version not available")
        raise InvalidStateError("A working course version already exists")

    if dto.copy_assessments:
        await assignment_repo.copy_assessments(
            source_version_id=dto.source_version_id,
            target_version_id=version_id,
        )

    version = await get_version(version_id, repo)

    await session.commit()
    return version


CreateNewVersionDep = Annotated[CourseVersion, Depends(create_version)]


async def update_version(
    dto: UpdateCourseVersionDTO,
    version: GetDraftDep,
    repo: CourseVersionRepoDep,
    session: DBSession,
) -> CourseVersion:
    changes = dto.model_dump(exclude_unset=True)
    if changes:
        for field, value in changes.items():
            setattr(version, field, value)
        version.updated_at = datetime.now(UTC)
        await repo.update(version)
    await session.commit()
    return version


UpdateVersionDep = Annotated[CourseVersion, Depends(update_version)]


async def delete_version(
    version: GetDraftDep,
    repo: CourseVersionRepoDep,
    session: DBSession,
) -> None:
    if await repo.active_count(version.course_id) <= 1:
        raise InvalidStateError("The only active course version cannot be deleted")
    apply_changes(version, deleted_at=datetime.now(UTC))
    await repo.update(version)
    await session.commit()


DeleteVersionDep = Annotated[None, Depends(delete_version)]


async def get_course_settings(version: GetVersionDep) -> CourseSettingsDTO:
    return CourseSettingsDTO.model_validate(version.course_settings)


GetCourseVersionSettingsDep = Annotated[CourseSettingsDTO, Depends(get_course_settings)]


async def get_assignment_settings(version: GetVersionDep) -> AssignmentSettingsDTO:
    return AssignmentSettingsDTO.model_validate(version.assignment_settings)


GetCourseVersionAssignmentSettingsDep = Annotated[
    AssignmentSettingsDTO, Depends(get_assignment_settings)
]


async def update_settings(
    dto: CourseSettingsUpdateDTO,
    version: GetDraftDep,
    repo: CourseVersionRepoDep,
    session: DBSession,
) -> CourseSettingsDTO:
    settings = CourseSettingsDTO.model_validate(
        version.course_settings | dto.model_dump(exclude_unset=True)
    )
    apply_changes(version, course_settings=settings.model_dump(mode="json"))
    await repo.update(version)
    await session.commit()
    return settings


UpdateSettingsDep = Annotated[CourseSettingsDTO, Depends(update_settings)]


async def update_assignment_settings(
    dto: AssignmentSettingsUpdateDTO,
    version: GetDraftDep,
    repo: CourseVersionRepoDep,
    session: DBSession,
) -> AssignmentSettingsDTO:
    settings = AssignmentSettingsDTO.model_validate(
        version.assignment_settings | dto.model_dump(exclude_unset=True)
    )
    apply_changes(version, assignment_settings=settings.model_dump(mode="json"))
    await repo.update(version)
    await session.commit()
    return settings


UpdateAssignmentSettingsDep = Annotated[AssignmentSettingsDTO, Depends(update_assignment_settings)]


async def publish_version(
    version: GetVersionDep,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    session: DBSession,
) -> CourseVersion:
    course = await course_repo.read(version.course_id)
    if course is None:
        raise NotFoundError("Course not found")
    if (
        version.status is CourseVersionStatus.PUBLISHED
        and course.published_version_id == version.id
    ):
        return version
    if version.status is not CourseVersionStatus.DRAFT:
        raise InvalidStateError("Only draft versions can be published")

    if course.published_version_id is not None:
        previous = await version_repo.read_with_course_id(course.id, course.published_version_id)
        if previous is None:
            raise NotFoundError("Published course version not found")
        previous.change_status(CourseVersionStatus.ARCHIVED)
        await version_repo.update(previous)
        # Освобождаем уникальный индекс опубликованной версии до смены статуса черновика.
        await session.flush()

    version.change_status(CourseVersionStatus.PUBLISHED)
    apply_changes(course, published_version_id=version.id)
    await version_repo.update(version)
    await course_repo.update(course)
    await session.commit()
    return version


PublishVersionDep = Annotated[CourseVersion, Depends(publish_version)]
