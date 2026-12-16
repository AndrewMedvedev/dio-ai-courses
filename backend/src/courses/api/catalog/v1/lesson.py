from typing import Any

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, status

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.catalog.lesson import (
    create_lesson,
    delete_lesson,
    get_lesson_basic_info,
    move_lesson,
    read_content_blocks,
    require_lesson_catalog_access,
    update_lesson,
)
from src.courses.api.dependencies.repos import (
    CourseRepoDep,
    CourseVersionRepoDep,
    LessonRepoDep,
    ModuleRepoDep,
    get_lesson_repo,
    get_module_repo,
)
from src.courses.application.catalog.dtos import MoveLessonDTO
from src.courses.application.catalog.dtos.basic import LessonBasicInfoDTO
from src.courses.application.catalog.dtos.lesson import (
    CreateLessonDTO,
    LessonResponse,
    UpdateLessonDTO,
)
from src.courses.domain.permissions.courses import DELETE, READ, UPDATE
from src.shared.dependencies import DBSession, EventDispatcherDep

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/lessons", tags=["Lessons"])


@router.post(
    "/{uid}",
    summary="Создать урок",
    description="Создаёт урок. При передаче идентификатора модуля сразу связывает урок с модулем.",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(check_access(UPDATE, get_module_repo))],
)
async def create(
    dto: CreateLessonDTO,
    uid: UUID,
    repo: LessonRepoDep,
    module_repo: ModuleRepoDep,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    session: DBSession,
    transaction: EventDispatcherDep,
) -> LessonResponse:
    return await create_lesson(
        uid,
        dto,
        repository=repo,
        module_repository=module_repo,
        course_repository=course_repo,
        version_repository=version_repo,
        transaction=transaction,
        session=session,
    )


@router.get(
    "/{uid}",
    summary="Получить информацию об уроке",
    description="Возвращает основную информацию об уроке без содержимого теоретических блоков.",
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(check_access(READ, get_lesson_repo)),
        Depends(require_lesson_catalog_access),
    ],
)
async def get_basic_info(
    repo: LessonRepoDep,
    uid: UUID,
) -> LessonBasicInfoDTO:
    return await get_lesson_basic_info(repo, uid)


@router.get(
    "/{uid}/theory",
    summary="Получить теоретический материал урока",
    description="Возвращает блоки теоретического содержимого указанного урока.",
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(check_access(READ, get_lesson_repo)),
        Depends(require_lesson_catalog_access),
    ],
)
async def get_theory(
    repo: LessonRepoDep,
    uid: UUID,
) -> list[dict[str, Any]]:
    return await read_content_blocks(repo, uid)


@router.patch(
    "/{uid}",
    summary="Обновить урок",
    description="Обновляет переданные поля урока. Неуказанные поля остаются без изменений.",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(UPDATE, get_lesson_repo))],
)
async def edit_lesson(
    uid: UUID,
    dto: UpdateLessonDTO,
    repo: LessonRepoDep,
    module_repo: ModuleRepoDep,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    session: DBSession,
    transaction: EventDispatcherDep,
) -> LessonResponse:
    return await update_lesson(
        uid,
        dto,
        repository=repo,
        module_repository=module_repo,
        course_repository=course_repo,
        version_repository=version_repo,
        transaction=transaction,
        session=session,
    )


@router.patch(
    "/{uid}/move",
    summary="Переставить урок",
    description="Меняет расположение урока в модуле",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(UPDATE, get_lesson_repo))],
)
async def move_lesson_placement(
    uid: UUID,
    dto: MoveLessonDTO,
    repo: LessonRepoDep,
    module_repo: ModuleRepoDep,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    session: DBSession,
    transaction: EventDispatcherDep,
) -> LessonResponse:
    return await move_lesson(
        lesson_id=uid,
        dto=dto,
        repository=repo,
        module_repository=module_repo,
        course_repository=course_repo,
        version_repository=version_repo,
        transaction=transaction,
        session=session,
    )


@router.delete(
    "/{uid}",
    summary="Удалить урок",
    description="Удаляет урок и связанные с ним данные.",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(check_access(DELETE, get_lesson_repo))],
)
async def delete(
    repo: LessonRepoDep,
    module_repo: ModuleRepoDep,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    session: DBSession,
    transaction: EventDispatcherDep,
    uid: UUID,
) -> None:
    return await delete_lesson(
        repo,
        transaction,
        uid,
        module_repo,
        course_repo,
        version_repo,
        session,
    )
