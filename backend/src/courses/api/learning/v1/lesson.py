from uuid import UUID

from fastapi import APIRouter, Depends, status

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.catalog.lesson import (
    RequireLessonMemberDep,
    require_lesson_access,
)
from src.courses.api.dependencies.learning.lesson_progress import (
    CreateLessonProgressDep,
    update,
)
from src.courses.api.dependencies.repos import (
    LessonProgressRepoDep,
    get_lesson_repo,
)
from src.courses.api.dependencies.services import get_progress
from src.courses.application.learning.dtos.progress import (
    LessonProgressResponse,
)
from src.courses.domain.permissions.courses import READ
from src.shared.dependencies.database import DBSession
from src.shared.utils.time import current_datetime

router = APIRouter(tags=["Lesson Learning Progress"])


@router.post(
    "/module/{module_id}/lessons/{uid}",  # noqa: FAST003
    summary="Создать прогресс урока",
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(check_access(READ, get_lesson_repo)),
        Depends(require_lesson_access),
    ],
)
async def create_lesson_progress(
    progress: CreateLessonProgressDep,
) -> LessonProgressResponse:
    return progress


@router.get(
    "/lessons/{uid}",
    summary="Получить прогресс урока",
    description="Возвращает сохранённую запись прогресса текущего участника по указанному уроку.",
    dependencies=[
        Depends(check_access(READ, get_lesson_repo)),
        Depends(require_lesson_access),
    ],
)
async def read_lesson_progress(
    uid: UUID,
    member: RequireLessonMemberDep,
    repo: LessonProgressRepoDep,
) -> LessonProgressResponse:
    result = await get_progress(
        member_id=member.id,
        resource_id=uid,
        repo=repo,
    )
    return LessonProgressResponse.model_validate(result)


@router.patch(
    "/lessons/{uid}",
    summary="Отметить теорию урока пройденной",
    description="Сохраняет время завершения теории. Практика и тест обновляются только после серверной проверки через событие.",
    dependencies=[
        Depends(check_access(READ, get_lesson_repo)),
        Depends(require_lesson_access),
    ],
)
async def mark_lesson_theory_completed(
    uid: UUID,
    member: RequireLessonMemberDep,
    repo: LessonProgressRepoDep,
    session: DBSession,
) -> LessonProgressResponse:
    progress = await get_progress(
        member_id=member.id,
        resource_id=uid,
        repo=repo,
    )
    return await update(
        repo=repo,
        session=session,
        theory_completed_at=current_datetime(),
        progress=progress,
    )
