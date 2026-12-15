from uuid import UUID

from fastapi import APIRouter, Depends, status

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.catalog.module import (
    create_module,
    delete_module,
    get_module_basic_info,
    move_module,
    update_module,
)
from src.courses.api.dependencies.repos import (
    CourseRepoDep,
    CourseVersionRepoDep,
    ModuleRepoDep,
    get_course_repo,
    get_module_repo,
)
from src.courses.application.catalog.dtos.basic import ModuleBasicInfoDTO
from src.courses.application.catalog.dtos.module import (
    CreateModuleDTO,
    ModuleResponse,
    MoveModuleDTO,
    UpdateModuleDTO,
)
from src.courses.domain.permissions.courses import READ, UPDATE
from src.shared.dependencies import DBSession

router = APIRouter(tags=["Modules"])


@router.post(
    "/courses/{uid}/versions/{version_id}/modules",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(check_access(UPDATE, get_course_repo))],
)
async def create(
    uid: UUID,
    version_id: UUID,
    dto: CreateModuleDTO,
    repo: ModuleRepoDep,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    session: DBSession,
) -> ModuleResponse:
    return await create_module(uid, version_id, dto, course_repo, version_repo, repo, session)


@router.get("/modules/{uid}", dependencies=[Depends(check_access(READ, get_module_repo))])
async def get_basic_info(uid: UUID, repo: ModuleRepoDep) -> ModuleBasicInfoDTO:
    return await get_module_basic_info(repo, uid)


@router.patch(
    "/courses/{uid}/versions/{version_id}/modules/{module_id}",
    dependencies=[Depends(check_access(UPDATE, get_course_repo))],
)
async def edit_module(
    uid: UUID,
    version_id: UUID,
    module_id: UUID,
    dto: UpdateModuleDTO,
    repo: ModuleRepoDep,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    session: DBSession,
) -> ModuleResponse:
    return await update_module(
        uid, version_id, module_id, dto, course_repo, version_repo, repo, session
    )


@router.patch(
    "/courses/{uid}/versions/{version_id}/modules/{module_id}/move",
    dependencies=[Depends(check_access(UPDATE, get_course_repo))],
)
async def move_module_placement(
    uid: UUID,
    version_id: UUID,
    module_id: UUID,
    dto: MoveModuleDTO,
    repo: ModuleRepoDep,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    session: DBSession,
) -> ModuleResponse:
    return await move_module(
        uid, version_id, module_id, dto, course_repo, version_repo, repo, session
    )


@router.delete(
    "/courses/{uid}/versions/{version_id}/modules/{module_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(check_access(UPDATE, get_course_repo))],
)
async def delete(
    uid: UUID,
    version_id: UUID,
    module_id: UUID,
    repo: ModuleRepoDep,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    session: DBSession,
) -> None:
    await delete_module(uid, version_id, module_id, course_repo, version_repo, repo, session)
