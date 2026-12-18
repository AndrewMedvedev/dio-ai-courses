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
    VersionRepoDep,
)
from src.courses.application.assessment.attempt_rules import require_assignment_type_enabled
from src.courses.application.assessment.dtos.version import MemberVersionResponse, VersionResponse
from src.courses.application.catalog.dtos.settings import AssignmentSettingsDTO
from src.courses.application.learning.access import require_lesson_navigation
from src.courses.domain.assessment.enums import AssignmentStatus, UnitType
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.domain.enrollment.vo import MemberRole
from src.iam.dependencies.identity import CurrentIdentity
from src.shared.domain.exceptions import ForbiddenError


async def read_teacher_version(
    uid: UUID,
    version_id: UUID,
    repo: VersionRepoDep,
) -> VersionResponse:
    version = await repo.read_with_assignment_id(uid, version_id)

    if version is None:
        raise NotFoundError("Assignment version not found")

    return VersionResponse.model_validate(version)


async def read_student_version(
    uid: UUID,
    version_id: UUID,
    identity: CurrentIdentity,
    assignment_repo: AssignmentRepoDep,
    version_repo: VersionRepoDep,
    program_repo: CourseVersionRepoDep,
    member_repo: MemberRepoDep,
    course_repo: CourseRepoDep,
    lesson_repo: LessonRepoDep,
    lesson_progress_repo: LessonProgressRepoDep,
) -> MemberVersionResponse:
    assignment = await assignment_repo.read(uid)
    if assignment is None or assignment.status is not AssignmentStatus.PUBLISHED:
        raise NotFoundError("Published assignment not found")
    version = await version_repo.read_with_assignment_id(uid, version_id)
    ownership = await assignment_repo.read_course_ownership(assignment.id)
    if ownership is None:
        raise NotFoundError("Assignment unit not found")

    course_id, _, course_version_id = ownership

    program = await program_repo.read_with_course_id(
        course_id,
        course_version_id,
    )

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

    if assignment.unit_type is UnitType.LESSON:
        await require_lesson_navigation(
            lesson_id=assignment.unit_id,
            member=member,
            lesson_repo=lesson_repo,
            course_version_repo=program_repo,
            progress_repo=lesson_progress_repo,
        )

    latest = await version_repo.read_latest_version(uid)
    if latest is None or latest.id != version.id:
        raise NotFoundError("Historical assignment version is not directly available")
    return MemberVersionResponse.model_validate(version)


GetTeacherVersionDep = Annotated[VersionResponse, Depends(read_teacher_version)]
GetStudentVersionDep = Annotated[MemberVersionResponse, Depends(read_student_version)]
