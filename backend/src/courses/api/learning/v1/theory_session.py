from typing import Annotated

import logging
from uuid import UUID

from ddf.application.utils import get_or_raise_not_found
from fastapi import APIRouter, Depends, Query, status

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.catalog.lesson import (
    RequireLessonMemberDep,
    require_lesson_access,
    require_lesson_member,
)
from src.courses.api.dependencies.repos import (
    LessonRepoDep,
    MemberRepoDep,
    TheorySessionRepoDep,
    get_lesson_repo,
)
from src.courses.application.learning.dtos.theory_session import (
    LessonTheorySessionFilters,
    LessonTheorySessionResponse,
    UpdateLessonTheorySessionDTO,
)
from src.courses.domain.learning.entities import (
    LessonTheorySession,
)
from src.courses.domain.permissions.courses import READ
from src.iam.dependencies import CurrentIdentity
from src.shared.dependencies import DBSession
from src.shared.domain.exceptions import ForbiddenError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/theory-sessions", tags=["Theory Sessions"])


@router.post(
    "/{uid}",
    summary="Создать сессию изучения теории",
    description="Создаёт сессию изучения теории для текущего пользователя и указанного урока.",
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(check_access(READ, get_lesson_repo)),
        Depends(require_lesson_access),
    ],
)
async def create(
    member: RequireLessonMemberDep,
    theory_session_repo: TheorySessionRepoDep,
    session: DBSession,
    uid: UUID,
) -> LessonTheorySessionResponse:
    result = await theory_session_repo.create(
        LessonTheorySession(
            lesson_id=uid,
            member_id=member.id,
        )
    )
    await session.commit()
    return LessonTheorySessionResponse.model_validate(result)


@router.patch(
    "/{theory_session_id}",
    summary="Обновить сессию изучения теории",
    description="Сохраняет переданные метрики сессии: активное время, глубину прокрутки и время завершения.",
    status_code=status.HTTP_200_OK,
)
async def update(
    repo: TheorySessionRepoDep,
    session: DBSession,
    theory_session_id: UUID,
    dto: UpdateLessonTheorySessionDTO,
    identity: CurrentIdentity,
    lesson_repo: LessonRepoDep,
    member_repo: MemberRepoDep,
) -> LessonTheorySessionResponse:
    theory_session = await get_or_raise_not_found(
        repo.read,
        theory_session_id,
        LessonTheorySession,
    )
    member = await require_lesson_member(
        uid=theory_session.lesson_id,
        identity=identity,
        lesson_repo=lesson_repo,
        member_repo=member_repo,
    )
    if theory_session.member_id != member.id:
        raise ForbiddenError

    theory_session.edit(**dto.model_dump(exclude_none=True))
    await repo.update(theory_session)
    await session.commit()
    return LessonTheorySessionResponse.model_validate(theory_session)


@router.get(
    "/{uid}/members/{member_id}",
    summary="Получить сессии изучения теории пользователя",
    description="Возвращает историю сессий изучения указанного урока выбранным пользователем с учётом фильтров по дате.",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(READ, get_lesson_repo))],
)
async def get(
    member_id: UUID,
    repo: TheorySessionRepoDep,
    uid: UUID,
    filters: Annotated[LessonTheorySessionFilters, Query()],
) -> list[LessonTheorySessionResponse]:
    result = await repo.find(lesson_id=uid, member_id=member_id, filters=filters)
    return [LessonTheorySessionResponse.model_validate(session) for session in result]
