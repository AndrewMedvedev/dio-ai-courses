from typing import Annotated, Any

from ddf.application.crud import Crud
from ddf.application.dtos import OffsetPagination, Page, Sort
from fastapi import Depends, Query

from src.iam.application.dtos import CreateRoleDTO, Identity, RoleResponse, UpdateRoleDTO
from src.iam.dependencies.repos import RoleRepositoryDep
from src.iam.domain.entities import Role
from src.iam.domain.exceptions import UnauthorizedError
from src.shared.dependencies import EventDispatcherDep

RoleCrud = Crud[
    Role,
    RoleResponse,
    CreateRoleDTO,
    UpdateRoleDTO,
    Identity,
    None,
    None,
    None,
]


async def create_handler(dto: CreateRoleDTO, identity: Identity | None = None) -> Role:
    if identity is None:
        raise UnauthorizedError("Identity is required to create a role.")
    return Role(
        name=dto.name,
        code=dto.code,
        description=dto.description,
        permissions=dto.permissions,
        author_id=identity.id,
        organization_id=identity.organization_id,
    )


async def update_handler(
    role: Role,
    dto: UpdateRoleDTO,
    options: Any | None = None,
) -> Role:
    role.update(
        name=dto.name,
        code=dto.code,
        description=dto.description,
    )
    return role


async def delete_handler(
    role: Role,
    options: Any | None = None,
) -> Role:
    role.remove()
    return role


def get_role_crud(
    transaction: EventDispatcherDep,
    role_repository: RoleRepositoryDep,
) -> RoleCrud:
    return RoleCrud(
        role_repository,
        transaction,
        RoleResponse.model_validate,
        create_handler=create_handler,
        update_handler=update_handler,
        delete_handler=delete_handler,
    )


async def get_roles_list(
    pagination: Annotated[OffsetPagination, Query()],
    role_repo: RoleRepositoryDep,
) -> Page[RoleResponse]:
    page = await role_repo.find(pagination, sort=Sort(field="created_at", direction="asc"))

    return page.map(
        lambda role: RoleResponse.model_validate(role, from_attributes=True),
    )


RolesListDep = Annotated[Page[RoleResponse], Depends(get_roles_list)]

RoleCrudDep = Annotated[RoleCrud, Depends(get_role_crud)]
