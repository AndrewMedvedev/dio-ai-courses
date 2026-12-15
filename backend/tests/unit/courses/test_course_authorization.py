from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from src.courses.application.catalog.policies import ManageCourseOptions
from src.courses.application.enrollment.access import course_access
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.domain.permissions.courses import UPDATE
from src.iam.application.dtos import Identity, IdentityType
from src.iam.application.policies import authorize
from src.iam.domain.exceptions import PermissionDeniedError


def _identity(*, organization_id, permissions=()) -> Identity:
    return Identity(
        id=uuid4(),
        type=IdentityType.USER,
        organization_id=organization_id,
        permissions=frozenset(permissions),
    )


def test_manage_course_policy_requires_permission_organization_and_teacher_role() -> None:
    organization_id = uuid4()
    teacher = _identity(organization_id=organization_id, permissions={UPDATE.code})
    course = ManageCourseOptions(
        creator_id=uuid4(),
        organization_id=organization_id,
        member_role=MemberRole.TEACHER,
    )
    authorize(teacher, UPDATE, course)

    without_permission = _identity(organization_id=organization_id)
    with pytest.raises(PermissionDeniedError):
        authorize(without_permission, UPDATE, course)

    student = _identity(organization_id=organization_id, permissions={UPDATE.code})
    with pytest.raises(PermissionDeniedError):
        authorize(
            student,
            UPDATE,
            ManageCourseOptions(
                creator_id=uuid4(),
                organization_id=organization_id,
                member_role=MemberRole.STUDENT,
            ),
        )

    foreign_org_teacher = _identity(
        organization_id=uuid4(),
        permissions={UPDATE.code},
    )
    with pytest.raises(PermissionDeniedError):
        authorize(foreign_org_teacher, UPDATE, course)


@pytest.mark.asyncio
async def test_course_access_authorizes_actual_resource_policy_and_owner_scope() -> None:
    identity = _identity(organization_id=uuid4(), permissions={UPDATE.code})
    course_id, course_version_id, creator_id = uuid4(), uuid4(), uuid4()
    repo = AsyncMock()
    repo.read_course_ownership.return_value = (course_id, creator_id, course_version_id)
    repo.read_course_organization_id.return_value = identity.organization_id
    member_repo = AsyncMock()
    member_repo.read_role.return_value = MemberRole.TEACHER

    await course_access(repo, member_repo, identity, UPDATE, course_id)

    repo.read_course_ownership.assert_awaited_once_with(course_id)
    repo.read_course_organization_id.assert_awaited_once_with(course_id)
    member_repo.read_role.assert_awaited_once_with(identity.id, course_id)

    repo.read_course_organization_id.return_value = uuid4()
    with pytest.raises(PermissionDeniedError):
        await course_access(repo, member_repo, identity, UPDATE, course_id)

    member_repo.read_role.return_value = MemberRole.STUDENT
    repo.read_course_organization_id.return_value = identity.organization_id
    with pytest.raises(PermissionDeniedError):
        await course_access(repo, member_repo, identity, UPDATE, course_id)
