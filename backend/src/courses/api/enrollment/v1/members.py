from typing import Annotated

import logging
from uuid import UUID

from ddf.application.dtos import CursorPagination, OffsetPagination, Page
from fastapi import APIRouter, Depends, Query, status

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.enrollment.member import (
    GetMemberPermsDep,
    SignCourseDep,
)
from src.courses.api.dependencies.repos import (
    CourseRepoDep,
    MemberRepoDep,
    get_course_repo,
    get_course_version_repo,
)
from src.courses.application.catalog.dtos.basic import CourseVersionBasicInfoDTO
from src.courses.application.enrollment.dtos.member import MemberResponse
from src.courses.domain.permissions.courses import READ, UPDATE
from src.iam.dependencies.identity import CurrentIdentity
from src.iam.domain.vo import PermissionGrant

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/members", tags=["Members"])


@router.post(
    "/{course_id}/enroll",  # noqa: FAST003
    summary="Записаться на курс",
    description="Записывает текущего пользователя на указанный курс.",
    status_code=status.HTTP_201_CREATED,
)
async def sign_up(member: SignCourseDep) -> MemberResponse:
    return member


@router.get(
    "",
    summary="Получить мои курсы",
    description="Возвращает курсы по версии программы, закреплённой за участником.",
    status_code=status.HTTP_200_OK,
)
async def get_courses(
    repo: CourseRepoDep,
    identity: CurrentIdentity,
    pagination: Annotated[OffsetPagination, Query()],
) -> Page[CourseVersionBasicInfoDTO]:
    return await repo.find_member_courses(
        identity.id,
        pagination,
        organization_id=identity.organization_id,
    )


@router.get(
    "/{uid}",
    summary="Получить список участников курса",
    description="Возвращает постраничный список пользователей, записанных на указанный курс.",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(UPDATE, get_course_repo))],
)
async def get_course_members(
    uid: UUID,
    repo: MemberRepoDep,
    pagination: Annotated[CursorPagination, Query()],
) -> Page[MemberResponse]:
    result = await repo.find_by_course(uid, pagination)
    return result.map(MemberResponse.model_validate)


@router.get(
    "/{uid}/permissions",  # noqa: FAST003
    status_code=status.HTTP_200_OK,
    summary="Получить права пользователя в курсе",
    description="Возвращает разрешения текущего пользователя в контексте курса.",
    dependencies=[Depends(check_access(READ, get_course_version_repo))],
)
async def get_my_course_permissions(
    permissions: GetMemberPermsDep,
) -> set[PermissionGrant]:
    return permissions
