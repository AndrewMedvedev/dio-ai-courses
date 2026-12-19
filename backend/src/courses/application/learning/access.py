from uuid import UUID

from ddf.application.exceptions import NotFoundError

from src.courses.application.catalog.enums import NavigationPolicy
from src.courses.application.catalog.repos import (
    CourseVersionRepository,
    LessonRepository,
)
from src.courses.application.learning.repos import LessonProgressRepository
from src.courses.domain.enrollment.entities import Member
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.domain.learning.entities import LessonProgress
from src.shared.domain.exceptions import ForbiddenError


async def require_previous_lesson_completed(
    progress: LessonProgress,
    course_version_id: UUID,
    course_version_repo: CourseVersionRepository,
) -> None:
    if progress.theory_completed_at is None:
        raise ForbiddenError("Complete the theory of the previous lesson first")

    settings = await course_version_repo.read_assignment_settings(course_version_id)
    if settings is None:
        raise ForbiddenError("Program assignment settings are unavailable")

    if settings.practice_enabled and progress.practice_completed_at is None:
        raise ForbiddenError("Complete the practice of the previous lesson first")

    if settings.tests_enabled and progress.test_completed_at is None:
        raise ForbiddenError("Complete the test of the previous lesson first")


async def require_lesson_navigation(
    lesson_id: UUID,
    member: Member,
    lesson_repo: LessonRepository,
    course_version_repo: CourseVersionRepository,
    progress_repo: LessonProgressRepository,
) -> None:
    if member.role in {MemberRole.TEACHER, MemberRole.MODERATOR}:
        return

    if member.course_version_id is None:
        raise ForbiddenError("Member has no assigned program")
    settings = await course_version_repo.read_course_settings(member.course_version_id)
    if settings is None:
        raise ForbiddenError("Member program settings are unavailable")

    if settings.navigation_policy == NavigationPolicy.FREE:
        return

    position = await lesson_repo.read_lesson_position(member.course_version_id, lesson_id)
    if position is None:
        raise NotFoundError("Lesson not found in course")
    _, previous_id = position
    if previous_id is None:
        return

    previous = await progress_repo.get_by_member(
        member_id=member.id,
        resource_id=previous_id,
    )
    if previous is None:
        raise ForbiddenError("Start the previous lesson first")

    if settings.navigation_policy == NavigationPolicy.SEQUENTIAL:
        return

    await require_previous_lesson_completed(
        progress=previous,
        course_version_id=member.course_version_id,
        course_version_repo=course_version_repo,
    )
