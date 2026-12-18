from typing import Annotated

from uuid import UUID

from ddf.application.utils import get_or_raise_not_found
from ddf.domain.utils import apply_changes
from fastapi import Depends

from src.courses.api.dependencies.repos import CourseRepoDep, CourseVersionRepoDep
from src.courses.application.catalog.dtos.course import (
    CourseCreateResponse,
    CourseResponse,
    CreateCourseDTO,
)
from src.courses.application.catalog.dtos.settings import (
    AssignmentSettingsDTO,
    CourseAvailabilityDTO,
    CourseAvailabilityUpdateDTO,
    CourseSettingsDTO,
)
from src.courses.application.catalog.dtos.version import (
    CourseVersionResponse,
)
from src.courses.domain.catalog.entities import Course, CourseVersion
from src.iam.dependencies import CurrentIdentity
from src.shared.dependencies import DBSession


async def create_course(
    dto: CreateCourseDTO,
    identity: CurrentIdentity,
    session: DBSession,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
) -> CourseCreateResponse:
    course = Course(
        creator_id=identity.id,
        organization_id=identity.organization_id,
    )
    version = CourseVersion(
        course_id=course.id,
        version=1,
        **dto.model_dump(),
        course_settings=CourseSettingsDTO().model_dump(mode="json"),
        assignment_settings=AssignmentSettingsDTO().model_dump(mode="json"),
    )
    await course_repo.create(course)
    await version_repo.create(version)
    await session.commit()
    return CourseCreateResponse(
        course=CourseResponse.model_validate(course),
        version=CourseVersionResponse.model_validate(version),
    )


CreateCourseVersionDep = Annotated[CourseCreateResponse, Depends(create_course)]


async def get_availability(
    uid: UUID,
    repo: CourseRepoDep,
) -> CourseAvailabilityDTO:
    course = await get_or_raise_not_found(repo.read, uid, Course)
    return CourseAvailabilityDTO.model_validate(course)


GetAvailabilityDep = Annotated[
    CourseAvailabilityDTO,
    Depends(get_availability),
]


async def update_availability(
    uid: UUID,
    dto: CourseAvailabilityUpdateDTO,
    session: DBSession,
    repo: CourseRepoDep,
) -> CourseAvailabilityDTO:
    course = await get_or_raise_not_found(repo.read, uid, Course)

    apply_changes(course, **dto.model_dump(exclude_unset=True))

    await repo.update(course)
    await session.commit()

    return CourseAvailabilityDTO.model_validate(course)


UpdateAvailabilityDep = Annotated[
    CourseAvailabilityDTO,
    Depends(update_availability),
]


async def get_course(uid: UUID, repo: CourseRepoDep) -> Course:
    return await get_or_raise_not_found(repo.read, uid, Course)


GetCourseDep = Annotated[Course, Depends(get_course)]
