from typing import Annotated

from uuid import UUID

from ddf.application.utils import get_or_raise_not_found
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.api.dependencies.repos import CourseRepoDep
from src.courses.application.catalog.dtos.course import (
    CourseResponse,
    CreateCourseDTO,
    UpdateCourseDTO,
)
from src.courses.application.catalog.dtos.settings import (
    AssignmentSettingsDTO,
    AssignmentSettingsUpdateDTO,
    CourseSettingsDTO,
    CourseSettingsUpdateDTO,
)
from src.courses.application.catalog.repos import CourseRepository
from src.courses.domain.catalog.entities import Course
from src.courses.domain.catalog.enums import CourseStatus
from src.iam.application.dtos import Identity
from src.shared.application.crud import Crud
from src.shared.dependencies import DBSession, TransactionDep
from src.shared.domain.exceptions import NotFoundError

CourseCrud = Crud[
    Course,  # pyright: ignore[reportInvalidTypeArguments]
    CourseResponse,
    CreateCourseDTO,
    UpdateCourseDTO,
    Identity,  # create options: creator_id
    None,  # read options
    None,  # update options: новый статус
    None,  # delete options
]


async def create_handler(
    dto: CreateCourseDTO,
    identity: Identity,
) -> Course:
    return Course(
        creator_id=identity.id,
        organization_id=identity.organization_id,
        version=1,
        title=dto.title,
        description=dto.description,
        difficulty=dto.difficulty,
        tags=dto.tags,
        course_settings=CourseSettingsDTO().model_dump(mode="json"),
        assignment_settings=AssignmentSettingsDTO().model_dump(mode="json"),
    )


async def update_handler(
    course: Course,
    dto: UpdateCourseDTO,
    options: None = None,
) -> Course:
    course.edit(
        title=dto.title,
        description=dto.description,
        difficulty=dto.difficulty,
        tags=dto.tags,
    )
    return course


async def delete_handler(
    course: Course,
    options: None = None,
) -> Course:
    course.change_status(CourseStatus.ARCHIVED)
    return course


def map_to_response(course: Course) -> CourseResponse:
    return CourseResponse.model_validate(
        course,
        from_attributes=True,
    )


async def change_course_status(
    course_id: UUID,
    status: CourseStatus,
    repository: CourseRepository,
    session: AsyncSession,
) -> None:
    course = await get_or_raise_not_found(repository.read, course_id, Course)
    course.change_status(status)
    await repository.update(course)
    await session.commit()


def get_course_crud(
    transaction: TransactionDep,
    repo: CourseRepoDep,
) -> CourseCrud:
    return CourseCrud(
        repository=repo,  # pyright: ignore[reportArgumentType]
        transaction=transaction,
        to_response=map_to_response,
        create_handler=create_handler,  # pyright: ignore[reportArgumentType]
        update_handler=update_handler,
        delete_handler=delete_handler,
    )


async def get_course_settings(
    repository: CourseRepository,
    course_id: UUID,
) -> CourseSettingsDTO:
    result = await repository.read_course_settings(course_id)
    if result is None:
        raise NotFoundError
    return result


async def get_assignment_settings(
    repository: CourseRepository,
    course_id: UUID,
) -> AssignmentSettingsDTO:
    result = await repository.read_assignment_settings(course_id)
    if result is None:
        raise NotFoundError
    return result


CourseCrudDep = Annotated[
    CourseCrud,
    Depends(get_course_crud),
]


async def update_settings(
    uid: UUID,
    dto: CourseSettingsUpdateDTO,
    repo: CourseRepoDep,
    session: DBSession,
) -> CourseSettingsDTO:
    course = await get_or_raise_not_found(repo.read, uid, Course)
    current = CourseSettingsDTO.model_validate(course.course_settings)
    updated = CourseSettingsDTO.model_validate(
        current.model_dump() | dto.model_dump(exclude_unset=True)
    )
    course.edit(course_settings=updated.model_dump(mode="json"))
    await repo.update(course)
    await session.commit()
    return updated


async def update_assignment_settings(
    uid: UUID,
    dto: AssignmentSettingsUpdateDTO,
    repo: CourseRepoDep,
    session: DBSession,
) -> AssignmentSettingsDTO:
    course = await get_or_raise_not_found(repo.read, uid, Course)
    current = AssignmentSettingsDTO.model_validate(course.assignment_settings)
    updated = AssignmentSettingsDTO.model_validate(
        current.model_dump() | dto.model_dump(exclude_unset=True)
    )
    course.edit(assignment_settings=updated.model_dump(mode="json"))
    await repo.update(course)
    await session.commit()
    return updated


UpdateSettingsDep = Annotated[
    CourseSettingsDTO,
    Depends(update_settings),
]

UpdateAssignmentSettingsDep = Annotated[
    AssignmentSettingsDTO,
    Depends(update_assignment_settings),
]
