import logging
from uuid import UUID

from fastapi import APIRouter, Depends, status

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.catalog.module import (
    ModuleCrudDep,
    delete_module,
    move_module,
)
from src.courses.api.dependencies.catalog.version import GetDraftDep
from src.courses.api.dependencies.repos import (
    CourseVersionRepoDep,
    MemberRepoDep,
    ModuleRepoDep,
    get_course_version_repo,
    get_module_repo,
)
from src.courses.api.dependencies.services import get_basic_info
from src.courses.application.catalog.dtos import MoveModuleDTO
from src.courses.application.catalog.dtos.basic import ModuleBasicInfoDTO
from src.courses.application.catalog.dtos.module import (
    CreateModuleDTO,
    ModuleResponse,
    UpdateModuleDTO,
)
from src.courses.domain.permissions.courses import READ, UPDATE
from src.iam.dependencies import CurrentIdentity
from src.shared.dependencies import DBSession, EventDispatcherDep

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/modules", tags=["Modules"])


@router.post(
    "/{uid}",
    summary="Создать модуль",
    description="Создаёт модуль в черновике. uid — идентификатор версии курса.",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(check_access(UPDATE, get_course_version_repo))],
)
async def create(
    crud: ModuleCrudDep,
    dto: CreateModuleDTO,
    version: GetDraftDep,
) -> ModuleResponse:
    return await crud.create(dto=dto, options=version.id)


@router.get(
    "/{uid}",
    summary="Получить информацию о модуле",
    description="Возвращает основную информацию о модуле и входящих в него уроках.",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(READ, get_module_repo))],
)
async def get_module_basic_info(
    repo: ModuleRepoDep,
    uid: UUID,
) -> ModuleBasicInfoDTO:
    return await get_basic_info(repo, uid)


@router.patch(
    "/{uid}",
    summary="Обновить модуль",
    description="Обновляет переданные поля модуля. Неуказанные поля остаются без изменений.",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(UPDATE, get_module_repo))],
)
async def edit_module(
    crud: ModuleCrudDep,
    uid: UUID,
    dto: UpdateModuleDTO,
) -> ModuleResponse:
    return await crud.update(uid, dto)


@router.patch(
    "/{uid}/move",
    summary="Переставить модуль",
    description="Меняет расположение модуля в курсе",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(UPDATE, get_module_repo))],
)
async def move_module_placement(
    uid: UUID,
    dto: MoveModuleDTO,
    repo: ModuleRepoDep,
    transaction: EventDispatcherDep,
    version_repo: CourseVersionRepoDep,
    member_repo: MemberRepoDep,
    identity: CurrentIdentity,
) -> ModuleResponse:
    return await move_module(
        module_id=uid,
        dto=dto,
        repository=repo,
        transaction=transaction,
        version_repo=version_repo,
        member_repo=member_repo,
        identity=identity,
    )


@router.delete(
    "/{uid}",
    summary="Удалить модуль",
    description="Удаляет модуль и его связь с курсом.",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(check_access(UPDATE, get_module_repo))],
)
async def delete(
    repo: ModuleRepoDep,
    uid: UUID,
    session: DBSession,
) -> None:
    return await delete_module(
        module_id=uid,
        repo=repo,
        session=session,
    )
