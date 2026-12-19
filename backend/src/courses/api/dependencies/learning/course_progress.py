from typing import Annotated

from uuid import UUID

from ddf.application.exceptions import AlreadyExistsError, NotFoundError
from fastapi import Depends

from src.courses.api.dependencies.repos import (
    CourseProgressRepoDep,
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
    member = await member_repo.read_active_member_for_course(
        user_id=identity.id,
        course_id=uid,
    )
    if member is None:
        raise NotFoundError("Active member program not found")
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
    version_repo: CourseVersionRepoDep,
    session: DBSession,
    member: GetMemberDep,
) -> CourseProgressResponse:
    if member.course_version_id is None:
        raise NotFoundError("Member program is not assigned")
    program = await version_repo.read(member.course_version_id)
    if program is None or program.course_id != member.course_id:
        raise NotFoundError("Member program not found")
    settings = CourseSettingsDTO.model_validate(program.course_settings)
    policy = settings.completion_policy

    progress = await repo.get_by_member(member.id, member.course_id)
    if progress is None:
        raise NotFoundError("Course progress not found")

    assignment_settings = AssignmentSettingsDTO.model_validate(program.assignment_settings)
    completed = total = 0
    if policy in (CourseCompletionPolicy.ALL_LESSONS, CourseCompletionPolicy.ALL_REQUIRED):
        # В all_required задания учитываются отдельно от теории уроков.
        include_tasks = policy == CourseCompletionPolicy.ALL_LESSONS
        completed, total = await repo.count_lesson_completion(
            member.course_version_id,
            progress.id,
            practice_enabled=include_tasks and assignment_settings.practice_enabled,
            tests_enabled=include_tasks and assignment_settings.tests_enabled,
        )
    if policy in (CourseCompletionPolicy.ALL_ASSIGNMENTS, CourseCompletionPolicy.ALL_REQUIRED):
        passed, assignments = await repo.count_assignment_completion(
            member.course_version_id,
            member.id,
            practice_enabled=assignment_settings.practice_enabled,
            tests_enabled=assignment_settings.tests_enabled,
        )
        completed += passed
        total += assignments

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
