from typing import Annotated

from uuid import UUID

from ddf.application.crud import Crud
from ddf.application.events import EventDispatcher
from ddf.application.exceptions import NotFoundError
from ddf.application.utils import get_or_raise_not_found
from ddf.domain.exceptions import InvalidStateError
from ddf.domain.utils import apply_changes
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.api.dependencies.catalog.version import get_draft, get_version
from src.courses.api.dependencies.repos import CourseVersionRepoDep, MemberRepoDep, ModuleRepoDep
from src.courses.application.catalog.dtos.module import (
    CreateModuleDTO,
    ModuleResponse,
    MoveModuleDTO,
    UpdateModuleDTO,
)
from src.courses.application.catalog.positioning import resolve_rank
from src.courses.application.catalog.repos import ModuleRepository
from src.courses.application.enrollment.access import course_access
from src.courses.domain.catalog.entities import Module
from src.courses.domain.permissions.courses import UPDATE
from src.iam.dependencies import CurrentIdentity
from src.shared.dependencies import EventDispatcherDep

ModuleCrud = Crud[
    Module,
    ModuleResponse,
    CreateModuleDTO,
    UpdateModuleDTO,
    UUID,
    None,
    None,
    None,
]


def make_create_handler(
    repo: ModuleRepoDep,
):
    async def create_handler(
        dto: CreateModuleDTO,
        course_version_id: UUID | None = None,
    ) -> Module:
        if course_version_id is None:
            raise ValueError("Course version is required.")

        siblings = await repo.list_positions(course_version_id)
        return Module(
            course_version_id=course_version_id,
            title=dto.title,
            description=dto.description,
            rank=resolve_rank(siblings, dto.position),
            learning_objectives=dto.learning_objectives,
        )

    return create_handler


async def update_handler(
    module: Module,
    dto: UpdateModuleDTO,
    options: None = None,
) -> Module:
    apply_changes(module, **dto.model_dump(exclude=None))
    return module


async def delete_module(repo: ModuleRepository, session: AsyncSession, module_id: UUID) -> None:
    module_exists = await repo.exists(module_id)
    if not module_exists:
        raise NotFoundError(f"Module with id {module_id} not found")
    await repo.delete(module_id)
    await session.commit()


def map_to_response(
    module: Module,
) -> ModuleResponse:
    return ModuleResponse.model_validate(
        module,
        from_attributes=True,
    )


def get_module_crud(
    transaction: EventDispatcherDep,
    repo: ModuleRepoDep,
) -> ModuleCrud:
    return ModuleCrud(
        repository=repo,  # pyright: ignore[reportArgumentType]
        dispatcher=transaction,
        to_response=map_to_response,
        create_handler=make_create_handler(repo),
        update_handler=update_handler,
    )


async def move_module(
    module_id: UUID,
    dto: MoveModuleDTO,
    *,
    repository: ModuleRepoDep,
    transaction: EventDispatcher,
    version_repo: CourseVersionRepoDep,
    member_repo: MemberRepoDep,
    identity: CurrentIdentity,
) -> ModuleResponse:
    module = await get_or_raise_not_found(
        repository.read,
        module_id,
        Module,
    )

    for version_id in {module.course_version_id, dto.course_version_id}:
        await course_access(version_repo, member_repo, identity, UPDATE, version_id)
        await get_draft(await get_version(version_id, version_repo))

    siblings = await repository.list_positions(dto.course_version_id)
    rank = resolve_rank(siblings, dto.position, exclude_id=module.id)
    module = await repository.move(module, dto.course_version_id, rank)
    if module is None:
        raise InvalidStateError("Module was moved concurrently.")
    await transaction(module)

    return ModuleResponse.model_validate(
        module,
        from_attributes=True,
    )


ModuleCrudDep = Annotated[
    ModuleCrud,
    Depends(get_module_crud),
]
