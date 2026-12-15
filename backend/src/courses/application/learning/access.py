from uuid import UUID

from src.courses.application.catalog.enums import NavigationPolicy
from src.courses.application.catalog.repos import (
    CourseRepository,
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
    course_repo: CourseRepository,
) -> None:
    if progress.theory_completed_at is None:
        raise ForbiddenError("Complete the theory of the previous lesson first")

    settings = await course_repo.read_assignment_settings_for_version(course_version_id)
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
    course_repo: CourseRepository,
    progress_repo: LessonProgressRepository,
) -> None:
    if member.role in {MemberRole.TEACHER, MemberRole.MODERATOR}:
        return

    if member.course_version_id is None:
        raise ForbiddenError("Student has no assigned program")
    settings = await course_repo.read_course_settings_for_version(member.course_version_id)
    if settings is None:
        raise ForbiddenError("Student program settings are unavailable")

    if settings.navigation_policy == NavigationPolicy.FREE:
        return

    previous_id = await lesson_repo.read_previous_lesson_id(member.course_version_id, lesson_id)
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
        course_repo=course_repo,
    )
