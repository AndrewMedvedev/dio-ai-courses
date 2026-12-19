from uuid import UUID

from fastapi import APIRouter, Depends, status

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.learning.module_progress import (
    CreateModuleProgressDep,
    RequireModuleMemberDep,
)
from src.courses.api.dependencies.repos import (
    ModuleProgressRepoDep,
    get_course_repo,
    get_module_repo,
)
from src.courses.api.dependencies.services import get_progress
from src.courses.application.learning.dtos.progress import (
    ModuleProgressResponse,
)
from src.courses.domain.permissions.courses import READ

router = APIRouter(tags=["Module Learning Progress"])


@router.post(
    "/courses/{uid}/modules/{module_id}",  # noqa: FAST003
    summary="Создать прогресс модуля",
    description=(
        "Создаёт запись прогресса текущего участника по модулю. "
        "Прогресс курса должен быть создан заранее."
    ),

    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(check_access(READ, get_course_repo))],
)
async def create_module_progress(
    progress: CreateModuleProgressDep,
) -> ModuleProgressResponse:
    return progress


@router.get(
    "/modules/{uid}",
    summary="Получить прогресс модуля",
    description="Возвращает сохранённую запись прогресса текущего участника по указанному модулю.",
    dependencies=[Depends(check_access(READ, get_module_repo))],
)
async def read_module_progress(
    uid: UUID,
    member: RequireModuleMemberDep,
    repo: ModuleProgressRepoDep,
) -> ModuleProgressResponse:
    result = await get_progress(
        member_id=member.id,
        resource_id=uid,
        repo=repo,
    )
    return ModuleProgressResponse.model_validate(result)
