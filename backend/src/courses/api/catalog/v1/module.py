from uuid import UUID

from fastapi import APIRouter, Depends, status

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.catalog.module import (
    create_module,
    delete_module,
    get_module_basic_info,
    get_module_member,
    move_module,
    update_module,
)
from src.courses.api.dependencies.repos import (
    CourseRepoDep,
    CourseVersionRepoDep,
    LessonRepoDep,
    ModuleRepoDep,
    get_course_repo,
    get_module_repo,
)
from src.courses.application.catalog.dtos.basic import ModuleBasicInfoDTO
from src.courses.application.catalog.dtos.lesson import CopyLessonDTO, LessonResponse
from src.courses.application.catalog.dtos.module import (
    CopyModuleDTO,
    CreateModuleDTO,
    ModuleResponse,
    MoveModuleDTO,
    UpdateModuleDTO,
)
from src.courses.application.catalog.services.material_copy import (
    copy_lesson as copy_lesson_operation,
)
from src.courses.application.catalog.services.material_copy import (
    copy_module as copy_module_operation,
)
from src.courses.domain.permissions.courses import READ, UPDATE
from src.shared.dependencies import DBSession

router = APIRouter(tags=["Modules"])


@router.post(
    "/courses/{uid}/versions/{version_id}/modules/copy",
    response_model=ModuleResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(check_access(UPDATE, get_course_repo))],
)
async def copy_module_endpoint(
    uid: UUID,
    version_id: UUID,
    dto: CopyModuleDTO,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    module_repo: ModuleRepoDep,
    session: DBSession,
) -> ModuleResponse:
    return await copy_module_operation(
        uid,
        version_id,
        dto,
        course_repo=course_repo,
        version_repo=version_repo,
        module_repo=module_repo,
        session=session,
    )


@router.post(
    "/courses/{uid}/versions/{version_id}/lessons/copy",
    response_model=LessonResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(check_access(UPDATE, get_course_repo))],
)
async def copy_lesson_endpoint(
    uid: UUID,
    version_id: UUID,
    dto: CopyLessonDTO,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    lesson_repo: LessonRepoDep,
    module_repo: ModuleRepoDep,
    session: DBSession,
) -> LessonResponse:
    return await copy_lesson_operation(
        uid,
        version_id,
        dto,
        course_repo=course_repo,
        version_repo=version_repo,
        lesson_repo=lesson_repo,
        module_repo=module_repo,
        session=session,
    )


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


@router.get(
    "/modules/{uid}",
    dependencies=[
        Depends(check_access(READ, get_module_repo)),
        Depends(get_module_member),
    ],
)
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
