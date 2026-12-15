from uuid import UUID

from ddf.application.exceptions import NotFoundError
from ddf.domain.exceptions import InvalidStateError
from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.application.catalog.dtos.basic import ModuleBasicInfoDTO
from src.courses.application.catalog.dtos.module import (
    CreateModuleDTO,
    ModuleResponse,
    MoveModuleDTO,
    UpdateModuleDTO,
)
from src.courses.application.catalog.repos import (
    CourseRepository,
    CourseVersionRepository,
    ModuleRepository,
)
from src.courses.domain.catalog.entities import Module
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.domain.catalog.ranking import rank_between


async def create_module(
    course_id: UUID,
    version_id: UUID,
    dto: CreateModuleDTO,
    course_repo: CourseRepository,
    version_repo: CourseVersionRepository,
    repo: ModuleRepository,
    session: AsyncSession,
) -> ModuleResponse:
    course = await course_repo.lock_for_update(course_id)
    if course is None or course.is_archived:
        raise NotFoundError("Active course not found")
    version = await version_repo.lock_for_update(course_id, version_id)
    if version is None:
        raise NotFoundError("Course version not found")
    if version.status is not CourseVersionStatus.DRAFT:
        raise InvalidStateError("Materials can only be changed in a draft program")
    before, after = await repo.find_rank_bounds(
        version_id, before_id=dto.position.before_id, after_id=dto.position.after_id
    )
    module = Module(
        course_version_id=version_id,
        title=dto.title,
        description=dto.description,
        rank=rank_between(before, after),
        learning_objectives=list(dto.learning_objectives),
    )
    await repo.create(module)
    await session.commit()
    return ModuleResponse.model_validate(module, from_attributes=True)


async def get_module_basic_info(repo: ModuleRepository, module_id: UUID) -> ModuleBasicInfoDTO:
    result = await repo.get_by_id_basic_info(module_id)
    if result is None:
        raise NotFoundError("Module not found")
    return result


async def update_module(
    course_id: UUID,
    version_id: UUID,
    module_id: UUID,
    dto: UpdateModuleDTO,
    course_repo: CourseRepository,
    version_repo: CourseVersionRepository,
    repo: ModuleRepository,
    session: AsyncSession,
) -> ModuleResponse:
    course = await course_repo.lock_for_update(course_id)
    if course is None or course.is_archived:
        raise NotFoundError("Active course not found")
    version = await version_repo.lock_for_update(course_id, version_id)
    if version is None or version.status is not CourseVersionStatus.DRAFT:
        raise InvalidStateError("Materials can only be changed in a draft program")
    module = await repo.read(module_id)
    if module is None or module.course_version_id != version_id:
        raise NotFoundError("Module does not belong to this course version")
    module.edit(
        title=dto.title, description=dto.description, learning_objectives=dto.learning_objectives
    )
    await repo.update(module)
    await session.commit()
    return ModuleResponse.model_validate(module, from_attributes=True)


async def move_module(
    course_id: UUID,
    version_id: UUID,
    module_id: UUID,
    dto: MoveModuleDTO,
    course_repo: CourseRepository,
    version_repo: CourseVersionRepository,
    repo: ModuleRepository,
    session: AsyncSession,
) -> ModuleResponse:
    course = await course_repo.lock_for_update(course_id)
    if course is None or course.is_archived:
        raise NotFoundError("Active course not found")
    version = await version_repo.lock_for_update(course_id, version_id)
    if version is None or version.status is not CourseVersionStatus.DRAFT:
        raise InvalidStateError("Materials can only be moved in a draft program")
    module = await repo.read(module_id)
    if module is None or module.course_version_id != version_id:
        raise NotFoundError("Module does not belong to this course version")
    before, after = await repo.find_rank_bounds(
        version_id,
        before_id=dto.position.before_id,
        after_id=dto.position.after_id,
        exclude_id=module.id,
    )
    module.rank = rank_between(before, after)
    await repo.update(module)
    await session.commit()
    return ModuleResponse.model_validate(module, from_attributes=True)


async def delete_module(
    course_id: UUID,
    version_id: UUID,
    module_id: UUID,
    course_repo: CourseRepository,
    version_repo: CourseVersionRepository,
    repo: ModuleRepository,
    session: AsyncSession,
) -> None:
    course = await course_repo.lock_for_update(course_id)
    if course is None or course.is_archived:
        raise NotFoundError("Active course not found")
    version = await version_repo.lock_for_update(course_id, version_id)
    if version is None or version.status is not CourseVersionStatus.DRAFT:
        raise InvalidStateError("Materials can only be deleted from a draft program")
    module = await repo.read(module_id)
    if module is None or module.course_version_id != version_id:
        raise NotFoundError("Module does not belong to this course version")
    await repo.delete(module_id)
    await session.commit()
