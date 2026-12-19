from typing import Annotated

from datetime import UTC, datetime
from uuid import UUID

from ddf.application.exceptions import NotFoundError
from ddf.domain.exceptions import InvalidStateError
from ddf.domain.utils import apply_changes
from fastapi import Depends

from src.courses.api.dependencies.repos import (
    AssignmentRepoDep,
    CourseVersionRepoDep,
    UnitRepoDep,
    VersionRepoDep,
)
from src.courses.application.assessment.dtos.assignment import (
    AssignmentResponse,
    CreateAssignmentDTO,
    CreateAssignmentRevisionDTO,
    CreateAssignmentVersionResponse,
)
from src.courses.application.assessment.dtos.version import VersionResponse
from src.courses.domain.assessment.entities import Assignment, AssignmentVersion
from src.courses.domain.assessment.enums import AssignmentSource, AssignmentStatus, UnitType
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.shared.dependencies import DBSession


async def get_assignment(
    uid: UUID,
    repo: AssignmentRepoDep,
) -> Assignment:
    assignment = await repo.read(uid)
    if assignment is None:
        raise NotFoundError("Assignment not found")

    return assignment


GetAssignmentDep = Annotated[Assignment, Depends(get_assignment)]


async def get_editable_assignment(
    assignment: GetAssignmentDep,
    repo: AssignmentRepoDep,
    course_version_repo: CourseVersionRepoDep,
) -> Assignment:
    ownership = await repo.read_course_ownership(assignment.id)
    if ownership is None:
        raise NotFoundError("Assignment unit not found")

    course_id, _, course_version_id = ownership

    version = await course_version_repo.read_with_course_id(
        course_id,
        course_version_id,
    )
    if version is None:
        raise NotFoundError("Course version not found")

    if version.status is not CourseVersionStatus.DRAFT:
        raise InvalidStateError("Assignments can only be edited in a draft course version")

    if assignment.status is AssignmentStatus.ARCHIVED:
        raise InvalidStateError("Archived assignments cannot be edited")

    return assignment


GetEditableAssignmentDep = Annotated[
    Assignment,
    Depends(get_editable_assignment),
]


async def create_assignment(
    uid: UUID,
    unit_type: UnitType,
    dto: CreateAssignmentDTO,
    unit_repo: UnitRepoDep,
    course_version_repo: CourseVersionRepoDep,
    assignment_repo: AssignmentRepoDep,
    version_repo: VersionRepoDep,
    session: DBSession,
) -> CreateAssignmentVersionResponse:
    ownership = await unit_repo.read_course_ownership(uid)
    if ownership is None:
        raise NotFoundError("Assignment unit not found")

    course_id, _, course_version_id = ownership

    if course_version_id is None:
        raise NotFoundError("Course version not found")

    course_version = await course_version_repo.read_with_course_id(
        course_id,
        course_version_id,
    )
    if course_version is None:
        raise NotFoundError("Course version not found")

    if course_version.status is not CourseVersionStatus.DRAFT:
        raise InvalidStateError("Assignments can only be created in a draft course version")

    assignment = Assignment(
        type=dto.type,
        source=AssignmentSource.TEACHER,
        status=AssignmentStatus.DRAFT,
        unit_type=unit_type,
        unit_id=uid,
    )

    version = AssignmentVersion(
        assignment_id=assignment.id,
        version=1,
        title=dto.title,
        description=dto.description,
        content=dto.content.model_dump(mode="json"),
        rules=dto.rules.model_dump(mode="json"),
    )

    await assignment_repo.create(assignment)
    await version_repo.create(version)
    await session.commit()

    return CreateAssignmentVersionResponse(
        assignment=AssignmentResponse.model_validate(assignment),
        version=VersionResponse.model_validate(version),
    )


CreateAssignmentDep = Annotated[
    CreateAssignmentVersionResponse,
    Depends(create_assignment),
]


async def create_revision(
    assignment: GetEditableAssignmentDep,
    dto: CreateAssignmentRevisionDTO,
    repo: VersionRepoDep,
    session: DBSession,
) -> VersionResponse:
    version = AssignmentVersion(
        assignment_id=assignment.id,
        version=await repo.next_number(assignment.id),
        title=dto.title,
        description=dto.description,
        content=dto.content.model_dump(mode="json"),
        rules=dto.rules.model_dump(mode="json"),
    )

    await repo.create(version)
    await session.commit()

    return VersionResponse.model_validate(version)


CreateRevisionDep = Annotated[VersionResponse, Depends(create_revision)]


async def publish_assignment(
    assignment: GetEditableAssignmentDep,
    repo: AssignmentRepoDep,
    session: DBSession,
) -> Assignment:
    if assignment.status is not AssignmentStatus.DRAFT:
        raise InvalidStateError("Only draft assignments can be published")

    assignment.change_status(AssignmentStatus.PUBLISHED)

    await repo.update(assignment)
    await session.commit()

    return assignment


PublishAssignmentDep = Annotated[
    Assignment,
    Depends(publish_assignment),
]


async def archive_assignment(
    assignment: GetEditableAssignmentDep,
    repo: AssignmentRepoDep,
    session: DBSession,
) -> None:
    assignment.change_status(AssignmentStatus.ARCHIVED)

    await repo.update(assignment)
    await session.commit()


ArchiveAssignmentDep = Annotated[None, Depends(archive_assignment)]


async def delete_assignment(
    assignment: GetEditableAssignmentDep,
    repo: AssignmentRepoDep,
    session: DBSession,
) -> None:
    if assignment.status is not AssignmentStatus.DRAFT:
        raise InvalidStateError("Only draft assignments can be deleted")

    apply_changes(assignment, deleted_at=datetime.now(UTC))
    await repo.update(assignment)
    await session.commit()


DeleteAssignmentDep = Annotated[None, Depends(delete_assignment)]
