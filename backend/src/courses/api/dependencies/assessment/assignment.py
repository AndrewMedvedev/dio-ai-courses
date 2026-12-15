from uuid import UUID

from ddf.application.exceptions import NotFoundError
from ddf.domain.exceptions import InvalidStateError
from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.application.assessment.dtos.assignment import (
    AssignmentResponse,
    CreateAssignmentDTO,
    CreateAssignmentRevisionDTO,
    CreateAssignmentVersionResponse,
)
from src.courses.application.assessment.dtos.version import VersionResponse
from src.courses.application.assessment.repos.assignment import AssignmentRepository
from src.courses.application.assessment.repos.version import VersionRepository
from src.courses.application.catalog.repos import (
    BasicCourseRepository,
    CourseRepository,
    CourseVersionRepository,
)
from src.courses.domain.assessment.entities import Assignment, AssignmentVersion
from src.courses.domain.assessment.enums import AssignmentSource, AssignmentStatus, UnitType
from src.courses.domain.catalog.enums import CourseVersionStatus


async def create(
    course_id: UUID,
    version_id: UUID,
    unit_id: UUID,
    unit_type: UnitType,
    dto: CreateAssignmentDTO,
    course_repo: CourseRepository,
    program_repo: CourseVersionRepository,
    unit_repo: BasicCourseRepository,
    version_repo: VersionRepository,
    assignment_repo: AssignmentRepository,
    session: AsyncSession,
) -> CreateAssignmentVersionResponse:
    try:
        course = await course_repo.lock_for_update(course_id)
        if course is None or course.is_archived:
            raise NotFoundError("Active course not found")
        program = await program_repo.lock_for_update(course_id, version_id)
        if program is None or program.status is not CourseVersionStatus.DRAFT:
            raise InvalidStateError("Assignments can only be created in a draft program")
        if unit_type is UnitType.COURSE:
            if unit_id != course_id:
                raise NotFoundError("Course-level assignment unit does not match the course")
        else:
            ownership = await unit_repo.read_course_ownership(unit_id)
            if ownership is None or ownership[2] != version_id or ownership[0] != course_id:
                raise NotFoundError("Assignment unit does not belong to the target program")

        assignment = Assignment(
            course_version_id=version_id,
            type=dto.type,
            source=AssignmentSource.TEACHER,
            status=AssignmentStatus.DRAFT,
            unit_type=unit_type,
            unit_id=unit_id,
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
    except BaseException:
        await session.rollback()
        raise


async def create_revision(
    assignment_id: UUID,
    dto: CreateAssignmentRevisionDTO,
    assignment_repo: AssignmentRepository,
    version_repo: VersionRepository,
    program_repo: CourseVersionRepository,
    course_repo: CourseRepository,
    module_repo: BasicCourseRepository,
    lesson_repo: BasicCourseRepository,
    session: AsyncSession,
) -> VersionResponse:
    try:
        first = await assignment_repo.read(assignment_id)
        if first is None:
            raise NotFoundError("Assignment not found")
        first_program = await program_repo.read(first.course_version_id)
        if first_program is None:
            raise NotFoundError("Assignment program not found")
        course = await course_repo.lock_for_update(first_program.course_id)
        if course is None or course.is_archived:
            raise NotFoundError("Active course not found")
        program = await program_repo.lock_for_update(
            first_program.course_id, first.course_version_id
        )
        if program is None or program.status is not CourseVersionStatus.DRAFT:
            raise InvalidStateError("Assignments can only be edited in a draft program")
        assignment = await assignment_repo.lock_for_update(assignment_id)
        if assignment is None or assignment.course_version_id != program.id:
            raise NotFoundError("Assignment not found in the target program")
        if assignment.status is AssignmentStatus.ARCHIVED:
            raise InvalidStateError("Archived assignments cannot be edited")
        if assignment.unit_type is UnitType.COURSE:
            if assignment.unit_id != program.course_id:
                raise NotFoundError("Course-level assignment unit is inconsistent")
        else:
            unit_repo = module_repo if assignment.unit_type is UnitType.MODULE else lesson_repo
            ownership = await unit_repo.read_course_ownership(assignment.unit_id)
            if (
                ownership is None
                or ownership[0] != program.course_id
                or ownership[2] != program.id
            ):
                raise NotFoundError("Assignment unit does not belong to its program")
        version = AssignmentVersion(
            assignment_id=assignment.id,
            version=await version_repo.next_number(assignment.id),
            title=dto.title,
            description=dto.description,
            content=dto.content.model_dump(mode="json"),
            rules=dto.rules.model_dump(mode="json"),
        )
        await version_repo.create(version)
        await session.commit()
        return VersionResponse.model_validate(version)
    except BaseException:
        await session.rollback()
        raise


async def change_status(
    unit_id: UUID,
    unit_type: UnitType,
    assignment_id: UUID,
    status: AssignmentStatus,
    repo: AssignmentRepository,
    course_repo: CourseRepository,
    program_repo: CourseVersionRepository,
    unit_repo: BasicCourseRepository,
    session: AsyncSession,
) -> Assignment:
    try:
        initial = await repo.read(assignment_id)
        if initial is None:
            raise NotFoundError("Assignment not found")
        program = await program_repo.read(initial.course_version_id)
        if program is None:
            raise NotFoundError("Assignment program not found")
        course = await course_repo.lock_for_update(program.course_id)
        if course is None or course.is_archived:
            raise NotFoundError("Active course not found")
        program = await program_repo.lock_for_update(program.course_id, initial.course_version_id)
        if program is None or program.status is not CourseVersionStatus.DRAFT:
            raise InvalidStateError("Assignments can only be changed in a draft program")
        assignment = await repo.lock_for_update(assignment_id)
        if assignment is None or assignment.course_version_id != program.id:
            raise NotFoundError("Assignment not found in the target program")
        if assignment.unit_type is not unit_type or assignment.unit_id != unit_id:
            raise NotFoundError("Assignment does not belong to the specified unit")
        if unit_type is UnitType.COURSE:
            if unit_id != course.id:
                raise NotFoundError("Course-level assignment unit does not match the course")
        else:
            ownership = await unit_repo.read_course_ownership(unit_id)
            if ownership is None or ownership[0] != course.id or ownership[2] != program.id:
                raise NotFoundError("Assignment unit does not belong to the target program")
        if assignment.status is AssignmentStatus.ARCHIVED:
            raise InvalidStateError("Archived assignments cannot be changed")
        if (
            status is AssignmentStatus.PUBLISHED
            and assignment.status is not AssignmentStatus.DRAFT
        ):
            raise InvalidStateError("Only draft assignments can be published")
        assignment.change_status(status)
        await repo.update(assignment)
        await session.commit()
        return assignment
    except BaseException:
        await session.rollback()
        raise
