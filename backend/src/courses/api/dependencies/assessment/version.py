from typing import Annotated

from uuid import UUID

from ddf.application.exceptions import NotFoundError
from fastapi import Depends

from src.courses.api.dependencies.repos import (
    AssignmentRepoDep,
    CourseRepoDep,
    CourseVersionRepoDep,
    LessonProgressRepoDep,
    LessonRepoDep,
    MemberRepoDep,
    ModuleRepoDep,
    VersionRepoDep,
)
from src.courses.application.assessment.attempt_rules import require_assignment_type_enabled
from src.courses.application.assessment.dtos.version import MemberVersionResponse, VersionResponse
from src.courses.application.catalog.dtos.settings import AssignmentSettingsDTO
from src.courses.application.enrollment.access import course_access
from src.courses.application.learning.access import require_lesson_navigation
from src.courses.domain.assessment.enums import AssignmentStatus, UnitType
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.domain.permissions.assessment import READ_REVIEW
from src.iam.dependencies.identity import CurrentIdentity
from src.shared.domain.exceptions import ForbiddenError


async def read_teacher_version(
    assignment_id: UUID,
    version_id: UUID,
    identity: CurrentIdentity,
    assignment_repo: AssignmentRepoDep,
    version_repo: VersionRepoDep,
    program_repo: CourseVersionRepoDep,
    course_repo: CourseRepoDep,
    member_repo: MemberRepoDep,
) -> VersionResponse:
    assignment = await assignment_repo.read(assignment_id)
    if assignment is None:
        raise NotFoundError("Assignment not found")
    version = await version_repo.read_with_assignment_id(assignment_id, version_id)
    if version is None:
        raise NotFoundError("Assignment version not found for this assignment")
    program = await program_repo.read(assignment.course_version_id)
    if program is None:
        raise NotFoundError("Assignment program not found")
    await course_access(course_repo, member_repo, identity, READ_REVIEW, program.course_id)
    return VersionResponse.model_validate(version)


async def read_student_version(
    assignment_id: UUID,
    version_id: UUID,
    identity: CurrentIdentity,
    assignment_repo: AssignmentRepoDep,
    version_repo: VersionRepoDep,
    program_repo: CourseVersionRepoDep,
    member_repo: MemberRepoDep,
    course_repo: CourseRepoDep,
    module_repo: ModuleRepoDep,
    lesson_repo: LessonRepoDep,
    lesson_progress_repo: LessonProgressRepoDep,
) -> MemberVersionResponse:
    assignment = await assignment_repo.read(assignment_id)
    if assignment is None or assignment.status is not AssignmentStatus.PUBLISHED:
        raise NotFoundError("Published assignment not found")
    version = await version_repo.read_with_assignment_id(assignment_id, version_id)
    program = await program_repo.read(assignment.course_version_id)
    if (
        version is None
        or program is None
        or program.status not in {CourseVersionStatus.PUBLISHED, CourseVersionStatus.ARCHIVED}
    ):
        raise NotFoundError("Assignment version not available")
    member = await member_repo.read_active_student_for_course(identity.id, program.course_id)
    if (
        member is None
        or member.role is not MemberRole.STUDENT
        or member.course_version_id != program.id
    ):
        raise NotFoundError("Assignment version not available")
    course_organization_id = await course_repo.read_course_organization_id(program.course_id)
    if course_organization_id is None:
        raise NotFoundError("Assignment version not available")
    if identity.organization_id != course_organization_id:
        raise ForbiddenError

    settings = AssignmentSettingsDTO.model_validate(program.assignment_settings)
    require_assignment_type_enabled(settings, assignment.type)

    if assignment.unit_type is UnitType.COURSE:
        ownership = await course_repo.read_course_ownership(assignment.unit_id)
        if (
            ownership is None
            or assignment.unit_id != program.course_id
            or ownership[0] != program.course_id
        ):
            raise NotFoundError("Assignment unit is not available")
    else:
        unit_repo = module_repo if assignment.unit_type is UnitType.MODULE else lesson_repo
        ownership = await unit_repo.read_course_ownership(assignment.unit_id)
        if ownership is None or ownership[0] != program.course_id or ownership[2] != program.id:
            raise NotFoundError("Assignment unit is not available")
        if assignment.unit_type is UnitType.LESSON:
            await require_lesson_navigation(
                lesson_id=assignment.unit_id,
                member=member,
                lesson_repo=lesson_repo,
                course_repo=course_repo,
                progress_repo=lesson_progress_repo,
            )

    latest = await version_repo.read_latest_version(assignment_id)
    if latest is None or latest.id != version.id:
        raise NotFoundError("Historical assignment version is not directly available")
    return MemberVersionResponse.model_validate(version)


GetTeacherVersionDep = Annotated[VersionResponse, Depends(read_teacher_version)]
GetStudentVersionDep = Annotated[MemberVersionResponse, Depends(read_student_version)]
