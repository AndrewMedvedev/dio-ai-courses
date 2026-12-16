from typing import Annotated

from datetime import datetime
from uuid import UUID

from ddf.application.exceptions import AlreadyExistsError, NotFoundError
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.api.dependencies.catalog.lesson import RequireLessonMemberDep
from src.courses.api.dependencies.repos import (
    LessonProgressRepoDep,
    LessonRepoDep,
    ModuleProgressRepoDep,
)
from src.courses.application.learning.dtos.progress import LessonProgressResponse
from src.courses.application.learning.repos import (
    LessonProgressRepository,
)
from src.courses.domain.learning.entities import LessonProgress
from src.shared.dependencies import DBSession


async def create(
    uid: UUID,
    module_id: UUID,
    member: RequireLessonMemberDep,
    repo: LessonProgressRepoDep,
    lesson_repo: LessonRepoDep,
    module_progress_repo: ModuleProgressRepoDep,
    session: DBSession,
) -> LessonProgressResponse:

    lesson = await lesson_repo.read_active_for_update(uid)
    if lesson is None or lesson.module_id != module_id:
        raise NotFoundError("Lesson not found in the requested module")

    module_progress = await module_progress_repo.get_by_member(
        member_id=member.id,
        resource_id=module_id,
    )
    if module_progress is None:
        raise NotFoundError("Module progress was not found")

    if await repo.exist_by_member(
        member_id=member.id,
        resource_id=uid,
    ):
        raise AlreadyExistsError(f"Lesson progress for lesson {uid} already exists")

    progress = LessonProgress(
        module_progress_id=module_progress.id,
        lesson_id=uid,
    )
    await repo.create(progress)
    await session.commit()

    return map_to_response(progress)


CreateLessonProgressDep = Annotated[
    LessonProgressResponse,
    Depends(create),
]


async def update(
    session: AsyncSession,
    repo: LessonProgressRepository,
    progress: LessonProgress,
    theory_completed_at: datetime,
) -> LessonProgressResponse:
    progress.theory_completed_at = theory_completed_at

    await repo.update(progress)
    await session.commit()

    return map_to_response(progress)


def map_to_response(progress: LessonProgress) -> LessonProgressResponse:
    return LessonProgressResponse.model_validate(
        progress,
        from_attributes=True,
    )
