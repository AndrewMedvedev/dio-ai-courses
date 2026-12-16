from typing import Annotated, cast

from collections.abc import Awaitable, Callable
from functools import wraps
from uuid import UUID

from ddf.application.exceptions import NotFoundError
from ddf.domain.exceptions import InvalidStateError
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.api.dependencies.repos import get_member_repo, get_module_repo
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
from src.courses.application.enrollment.repos import MemberRepository
from src.courses.domain.catalog.entities import Module
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.domain.catalog.ranking import rank_between
from src.courses.domain.enrollment.vo import MemberRole
from src.iam.dependencies import CurrentIdentity
from src.shared.domain.exceptions import ForbiddenError


def _rollback_on_failure[**P, R](
    operation: Callable[P, Awaitable[R]],
) -> Callable[P, Awaitable[R]]:
    @wraps(operation)
    async def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
        session = cast(AsyncSession, kwargs.get("session") if "session" in kwargs else args[-1])
        try:
            return await operation(*args, **kwargs)
        except BaseException:
            await session.rollback()
            raise

    return wrapped


@_rollback_on_failure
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


async def get_module_member(
    uid: UUID,
    identity: CurrentIdentity,
    module_repo: Annotated[ModuleRepository, Depends(get_module_repo)],
    member_repo: Annotated[MemberRepository, Depends(get_member_repo)],
) -> None:
    ownership = await module_repo.read_course_ownership(uid)
    if ownership is None:
        raise NotFoundError("Module not found")

    course_id, _, version_id = ownership
    role = await member_repo.read_role(identity.id, course_id)
    if role is not MemberRole.STUDENT:
        return

    member = await member_repo.read_active_student_for_course(
        user_id=identity.id,
        course_id=course_id,
    )
    if member is None or member.course_version_id != version_id:
        raise ForbiddenError


RequireModuleMemberDep = Annotated[None, Depends(get_module_member)]


async def get_module_basic_info(repo: ModuleRepository, module_id: UUID) -> ModuleBasicInfoDTO:
    result = await repo.get_by_id_basic_info(module_id)
    if result is None:
        raise NotFoundError("Module not found")
    return result


@_rollback_on_failure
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
    await repo.lock_module(module_id)
    ownership = await repo.read_course_ownership(module_id)
    module = await repo.read_active_for_update(module_id) if ownership is not None else None
    if (
        ownership is None
        or ownership[0] != course_id
        or ownership[2] != version_id
        or module is None
        or module.course_version_id != version_id
    ):
        raise NotFoundError("Module does not belong to this course version")
    module.edit(
        title=dto.title, description=dto.description, learning_objectives=dto.learning_objectives
    )
    await repo.update(module)
    await session.commit()
    return ModuleResponse.model_validate(module, from_attributes=True)


@_rollback_on_failure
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
    await repo.lock_module(module_id)
    ownership = await repo.read_course_ownership(module_id)
    module = await repo.read_active_for_update(module_id) if ownership is not None else None
    if (
        ownership is None
        or ownership[0] != course_id
        or ownership[2] != version_id
        or module is None
        or module.course_version_id != version_id
    ):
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


@_rollback_on_failure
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
    await repo.lock_module(module_id)
    ownership = await repo.read_course_ownership(module_id)
    module = await repo.read_active_for_update(module_id) if ownership is not None else None
    if (
        ownership is None
        or ownership[0] != course_id
        or ownership[2] != version_id
        or module is None
        or module.course_version_id != version_id
    ):
        raise NotFoundError("Module does not belong to this course version")
    if await repo.has_delete_dependencies(module_id):
        raise InvalidStateError("Module has assignments or learning results and cannot be deleted")
    await repo.delete(module_id)
    await session.commit()
