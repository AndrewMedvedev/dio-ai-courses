from uuid import UUID

from ddf.application.exceptions import AlreadyExistsError, NotFoundError
from ddf.domain.exceptions import InvalidStateError
from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.application.catalog.enums import CourseCompletionPolicy
from src.courses.application.catalog.repos import CourseRepository
from src.courses.application.learning.dtos.progress import CourseProgressResponse
from src.courses.application.learning.repos import CourseProgressRepository
from src.courses.domain.learning.entities import CourseProgress
from src.iam.application.dtos import Identity


async def create(
    repo: CourseProgressRepository,
    user_id: UUID,
    course_id: UUID,
    session: AsyncSession,
) -> CourseProgressResponse:
    if await repo.exist_by_user(user_id, course_id):
        raise AlreadyExistsError(f"Course progress for user {user_id} already exists")

    progress = CourseProgress(
        user_id=user_id,
        course_id=course_id,
        progress_percent=0,
    )
    await repo.create(progress)
    await session.commit()

    return map_to_response(progress)


async def update(
    repo: CourseProgressRepository,
    course_repo: CourseRepository,
    session: AsyncSession,
    course_id: UUID,
    identity: Identity,
) -> CourseProgressResponse:
    settings = await course_repo.read_course_settings(course_id)
    policy = settings.completion_policy

    if policy == CourseCompletionPolicy.CUSTOM:
        raise InvalidStateError("Custom course completion criteria are not configured")
    if policy != CourseCompletionPolicy.ALL_LESSONS:
        raise InvalidStateError(
            f"Assignment-based progress calculation is not supported: {policy.value}"
        )

    progress = await repo.get_by_user(identity.id, course_id, lock=True)
    if progress is None:
        raise NotFoundError("Course progress not found")

    assignment_settings = await course_repo.read_assignment_settings(course_id)
    completed, total = await repo.count_lesson_completion(
        course_id,
        progress.id,
        practice_enabled=assignment_settings.practice_enabled,
        tests_enabled=assignment_settings.tests_enabled,
    )

    progress.progress_percent = _percentage(completed, total)
    await repo.update(progress)
    await session.commit()
    return map_to_response(progress)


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
