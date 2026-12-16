from typing import Annotated

import logging
from uuid import UUID

from ddf.application.dtos import CursorPagination, OffsetPagination, Page
from fastapi import APIRouter, Depends, Query, status

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.enrollment.member import GetMemberPermsDep, sign_course
from src.courses.api.dependencies.repos import (
    CourseRepoDep,
    CourseVersionRepoDep,
    MemberRepoDep,
    get_course_repo,
)
from src.courses.application.catalog.dtos.course import CourseListResponse
from src.courses.application.enrollment.dtos.member import MemberResponse
from src.courses.domain.permissions.courses import READ, UPDATE
from src.iam.dependencies.identity import CurrentIdentity
from src.iam.domain.vo import PermissionGrant
from src.shared.dependencies import DBSession

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/members", tags=["Members"])


@router.post(
    "/{course_id}/enroll",
    summary="Записаться на курс",
    description="Записывает текущего пользователя на указанный курс.",
    status_code=status.HTTP_201_CREATED,
)
async def sign_up(
    member_repo: MemberRepoDep,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    session: DBSession,
    identity: CurrentIdentity,
    course_id: UUID,
) -> MemberResponse:
    return await sign_course(
        member_repo=member_repo,
        course_repo=course_repo,
        version_repo=version_repo,
        session=session,
        identity=identity,
        course_id=course_id,
    )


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
) -> Page[CourseListResponse]:
    result = await repo.find_member_courses(
        identity.id, pagination, organization_id=identity.organization_id
    )
    return result


@router.get(
    "/{uid}",
    summary="Получить список студентов курса",
    description="Возвращает постраничный список пользователей, записанных на указанный курс.",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(UPDATE, get_course_repo))],
)
async def get_course_students(
    uid: UUID,
    repo: MemberRepoDep,
    pagination: Annotated[CursorPagination, Query()],
) -> Page[MemberResponse]:
    result = await repo.find_by_course(uid, pagination)
    return result.map(MemberResponse.model_validate)


@router.get(
    "/{uid}/permissions",
    status_code=status.HTTP_200_OK,
    summary="Получить права пользователя в курсе",
    description="Возвращает разрешения текущего пользователя в контексте курса.",
    dependencies=[Depends(check_access(READ, get_course_repo))],
)
async def get_my_course_permissions(
    uid: UUID,
    permissions: GetMemberPermsDep,
) -> set[PermissionGrant]:
    return permissions
