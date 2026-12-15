from typing import Annotated

from uuid import UUID

from ddf.application.exceptions import AlreadyExistsError, NotFoundError
from ddf.domain.exceptions import InvalidStateError
from fastapi import Depends

from src.courses.api.dependencies.repos import (
    CourseProgressRepoDep,
    CourseRepoDep,
    CourseVersionRepoDep,
    MemberRepoDep,
)
from src.courses.application.catalog.dtos.settings import AssignmentSettingsDTO, CourseSettingsDTO
from src.courses.application.catalog.enums import CourseCompletionPolicy
from src.courses.application.learning.dtos.progress import CourseProgressResponse
from src.courses.domain.enrollment.entities import Member
from src.courses.domain.learning.entities import CourseProgress
from src.iam.dependencies import CurrentIdentity
from src.shared.dependencies import DBSession


async def get_member(
    uid: UUID,
    identity: CurrentIdentity,
    member_repo: MemberRepoDep,
) -> Member:
    member = await member_repo.read_active_student_for_course(
        user_id=identity.id,
        course_id=uid,
    )
    if member is None:
        raise NotFoundError("Active student program not found")
    return member


GetMemberDep = Annotated[Member, Depends(get_member)]


async def create(
    repo: CourseProgressRepoDep,
    member: GetMemberDep,
    session: DBSession,
) -> CourseProgressResponse:
    if await repo.exist_by_member(member.id, member.course_id):
        raise AlreadyExistsError("Course progress for member already exists")

    progress = CourseProgress(
        member_id=member.id,
        course_id=member.course_id,
        progress_percent=0,
    )
    await repo.create(progress)
    await session.commit()

    return map_to_response(progress)


CreateCourseProgressDep = Annotated[CourseProgressResponse, Depends(create)]


async def update(
    repo: CourseProgressRepoDep,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    session: DBSession,
    member: GetMemberDep,
) -> CourseProgressResponse:
    if member.course_version_id is None:
        raise NotFoundError("Student program is not assigned")
    program = await version_repo.read(member.course_version_id)
    if program is None:
        raise NotFoundError("Student program not found")
    settings = CourseSettingsDTO.model_validate(program.course_settings)
    policy = settings.completion_policy

    if policy == CourseCompletionPolicy.CUSTOM:
        raise InvalidStateError("Custom course completion criteria are not configured")
    if policy != CourseCompletionPolicy.ALL_LESSONS:
        raise InvalidStateError(
            f"Assignment-based progress calculation is not supported: {policy.value}"
        )

    progress = await repo.get_by_member(member.id, member.course_id, lock=True)
    if progress is None:
        raise NotFoundError("Course progress not found")

    assignment_settings = AssignmentSettingsDTO.model_validate(program.assignment_settings)
    completed, total = await repo.count_lesson_completion(
        member.course_version_id,
        progress.id,
        practice_enabled=assignment_settings.practice_enabled,
        tests_enabled=assignment_settings.tests_enabled,
    )

    progress.progress_percent = _percentage(completed, total)
    await repo.update(progress)
    await session.commit()
    return map_to_response(progress)


UpdateCourseProgressDep = Annotated[CourseProgressResponse, Depends(update)]


def _percentage(completed: int, total: int) -> float:
    if not total:
        return 0
    if completed == total:
        return 100
    return min(round(completed * 100 / total, 2), 99.99)


def map_to_response(progress: CourseProgress) -> CourseProgressResponse:
    return CourseProgressResponse.model_validate(
        progress,
        from_attributes=True,
    )
