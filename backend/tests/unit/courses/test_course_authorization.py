from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from src.courses.application.catalog.policies import ManageCourseOptions
from src.courses.application.enrollment.access import course_access
from src.courses.application.enrollment.permissions import resolve_course_permissions
from src.courses.application.enrollment.policies import InviteCourseOptions
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.domain.permissions.courses import UPDATE
from src.courses.domain.permissions.invitations import INVITE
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


@pytest.mark.parametrize(
    ("subject", "role", "allowed"),
    [
        ("owner", None, True),
        ("member", MemberRole.TEACHER, True),
        ("member", MemberRole.MODERATOR, True),
        ("member", MemberRole.STUDENT, False),
    ],
)
def test_resolve_course_permissions_includes_invite_for_authorized_course_roles(
    subject, role, allowed
) -> None:
    organization_id = uuid4()
    creator_id = uuid4()
    identity = _identity(
        organization_id=organization_id,
        permissions={INVITE.code},
    )
    options = ManageCourseOptions(
        creator_id=identity.id if subject == "owner" else creator_id,
        organization_id=organization_id,
        member_role=role,
    )

    grants = resolve_course_permissions(identity, options)

    assert any(grant.permission == INVITE.code for grant in grants) is allowed


def test_resolve_course_permissions_denies_invite_for_foreign_org_or_missing_permission() -> None:
    organization_id = uuid4()
    resource = ManageCourseOptions(
        creator_id=uuid4(),
        organization_id=organization_id,
        member_role=MemberRole.TEACHER,
    )
    foreign_identity = _identity(
        organization_id=uuid4(),
        permissions={INVITE.code},
    )
    without_permission = _identity(organization_id=organization_id)

    assert not any(
        grant.permission == INVITE.code
        for grant in resolve_course_permissions(foreign_identity, resource)
    )
    assert not any(
        grant.permission == INVITE.code
        for grant in resolve_course_permissions(without_permission, resource)
    )


def test_invite_course_options_still_enforces_assignable_role() -> None:
    organization_id = uuid4()
    identity = _identity(organization_id=organization_id, permissions={INVITE.code})
    resource = InviteCourseOptions(
        creator_id=uuid4(),
        organization_id=organization_id,
        member_role=MemberRole.MODERATOR,
        assigned_role=MemberRole.TEACHER,
    )

    with pytest.raises(PermissionDeniedError):
        authorize(identity, INVITE, resource)
