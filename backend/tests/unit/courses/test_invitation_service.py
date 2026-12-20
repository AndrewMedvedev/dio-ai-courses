import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, create_autospec
from uuid import uuid4

import pytest
from ddf.application.dtos import OffsetPagination
from ddf.application.exceptions import AlreadyExistsError
from ddf.domain.exceptions import InvalidStateError
from ddf.domain.vo import Email

from src.courses.application.enrollment.dtos import InvitationCreateDTO
from src.courses.application.enrollment.services import InvitationService
from src.courses.domain.catalog.entities import Course, CourseVersion
from src.courses.domain.catalog.enums import CourseVersionStatus, CourseVisibility, DifficultyLevel
from src.courses.domain.enrollment.entities import Invitation, Member
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.domain.permissions.invitations import INVITE
from src.courses.infra.enrollment.database.repos.invitation import SqlInvitationRepository
from src.courses.infra.enrollment.external_apis import invite_user_in_organization
from src.iam.application.dtos import Identity, IdentityType
from src.iam.domain.exceptions import PermissionDeniedError
from src.shared.domain.exceptions import ForbiddenError


def _setup(role=MemberRole.MEMBER):
    course_id, version_id, user_id, org_id = uuid4(), uuid4(), uuid4(), uuid4()
    course = Course(
        id=course_id,
        creator_id=user_id,
        organization_id=org_id,
        visibility=CourseVisibility.PUBLIC,
        published_version_id=version_id,
    )
    version = CourseVersion(
        course_id=course_id,
        version=2,
        title="v2",
        description="",
        difficulty=DifficultyLevel.BEGINNER,
        tags=[],
        course_settings={},
        assignment_settings={},
        status=CourseVersionStatus.PUBLISHED,
    )
    version.id = version_id
    invitation = Invitation.create(
        title="v1",
        course_id=course_id,
        email=Email("learner@example.com"),
        invited_by=uuid4(),
        role=role,
    )
    course_repo, version_repo, member_repo = AsyncMock(), AsyncMock(), AsyncMock()
    invitation_repo, iam_repo, org_repo, dispatcher = (
        AsyncMock(),
        AsyncMock(),
        AsyncMock(),
        AsyncMock(),
    )
    course_repo.read.return_value = course
    course_repo.lock_for_update.return_value = course
    version_repo.read_for_course.return_value = version
    version_repo.read.return_value = version
    version_repo.read_with_course_id.return_value = version
    member_repo.read_with_course_id.return_value = None
    member_repo.exists.return_value = False
    member_repo.create.side_effect = lambda member: member
    invitation_repo.get_active.return_value = None
    invitation_repo.get_by_token.return_value = invitation
    invitation_repo.read.return_value = invitation
    session = AsyncMock()
    service = InvitationService(
        dispatcher,
        invitation_repo,
        course_repo,
        version_repo,
        member_repo,
        iam_repo,
        org_repo,
        session,
    )
    identity = Identity(
        id=user_id,
        type=IdentityType.USER,
        organization_id=org_id,
        email=Email("learner@example.com"),
        permissions=frozenset({INVITE.code}),
    )
    return (
        service,
        course,
        version,
        invitation,
        identity,
        invitation_repo,
        course_repo,
        version_repo,
        member_repo,
        iam_repo,
        org_repo,
        dispatcher,
    )


@pytest.mark.asyncio
async def test_invitation_reads_refresh_existing_identity_map_entities():
    session = AsyncMock()
    result = MagicMock()
    result.scalar_one_or_none.return_value = None
    session.execute.return_value = result
    repository = SqlInvitationRepository(session)

    await repository.get_by_token("token")
    token_statement = session.execute.await_args.args[0]
    await repository.read(uuid4())
    id_statement = session.execute.await_args.args[0]
    await repository.get_active(Email("expired@example.com"), uuid4())
    active_statement = session.execute.await_args.args[0]

    assert token_statement._execution_options["populate_existing"] is True
    assert id_statement._execution_options["populate_existing"] is True
    assert "expires_at" in str(active_statement)


@pytest.mark.asyncio
async def test_accept_student_uses_current_published_version_not_invitation_version():
    args = _setup()
    (
        service,
        _,
        version,
        invitation,
        identity,
        invitation_repo,
        course_repo,
        version_repo,
        member_repo,
        _,
        _,
        dispatcher,
    ) = args
    result = await service.accept(invitation.token, identity)
    created = member_repo.create.await_args.args[0]
    assert created.role is MemberRole.STUDENT
    assert created.course_version_id == version.id
    assert invitation.is_used
    assert result.course_id == invitation.course_id
    course_repo.lock_for_update.assert_awaited_once()
    version_repo.read_for_course.assert_awaited_once()
    invitation_repo.update.assert_awaited_once_with(invitation)
    dispatcher.assert_awaited_once_with(created, invitation)
    assert invitation_repo.update.await_args_list[0].args[0].is_used
    assert invitation_repo.update.await_args_list[0].args[0].used_at is not None


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [MemberRole.TEACHER, MemberRole.MODERATOR])
async def test_accept_managing_role_has_no_learning_binding(role):
    service, _, _, _, identity, _, _, version_repo, member_repo, _, _, _ = _setup(role)
    await service.accept("token", identity)
    assert member_repo.create.await_args.args[0].course_version_id is None
    version_repo.read_for_course.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_rejects_archived_course_before_iam_or_organization_side_effects():
    args = _setup()
    service, course, _, _, identity, _, course_repo, _, _, iam_repo, org_repo, dispatcher = args
    course.archived_at = datetime.now(UTC)
    with pytest.raises(InvalidStateError):
        await service.create(
            course.id,
            InvitationCreateDTO(email="new@example.com", role=MemberRole.STUDENT),
            identity,
        )
    course_repo.lock_for_update.assert_awaited_once_with(course.id)
    iam_repo.get_user_by_email.assert_not_awaited()
    iam_repo.invite_user_in_system.assert_not_awaited()
    org_repo.assert_not_awaited()
    dispatcher.assert_not_awaited()


@pytest.mark.asyncio
async def test_existing_user_organization_invite_matches_autospec_signature():
    (
        service,
        course,
        version,
        _,
        identity,
        invitation_repo,
        _,
        version_repo,
        _,
        iam_repo,
        _,
        dispatcher,
    ) = _setup()
    iam_repo.get_user_by_email.return_value = SimpleNamespace(id=uuid4())
    iam_repo.get_user_membership.return_value = None
    org_repo = create_autospec(invite_user_in_organization, spec_set=True)
    service.organization_repo = org_repo
    invitation_repo.get_active.return_value = None
    version_repo.read.return_value = version

    await service.create(
        course.id,
        InvitationCreateDTO(email="existing@example.com", role=MemberRole.STUDENT),
        identity,
    )

    org_repo.assert_awaited_once()
    dto = org_repo.await_args.kwargs["dto"]
    assert dto.email == "existing@example.com"
    assert dto.granted_roles == set()
    assert "client" not in org_repo.await_args.kwargs
    dispatcher.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_rejects_active_invitation_with_different_role_before_side_effects():
    (
        service,
        course,
        _,
        invitation,
        identity,
        invitation_repo,
        course_repo,
        _,
        _,
        iam_repo,
        org_repo,
        dispatcher,
    ) = _setup(MemberRole.TEACHER)
    invitation_repo.get_active.return_value = invitation

    with pytest.raises(InvalidStateError, match="role"):
        await service.create(
            course.id,
            InvitationCreateDTO(email="learner@example.com", role=MemberRole.STUDENT),
            identity,
        )

    course_repo.lock_for_update.assert_awaited_once_with(course.id)
    iam_repo.get_user_by_email.assert_not_awaited()
    iam_repo.invite_user_in_system.assert_not_awaited()
    org_repo.assert_not_awaited()
    invitation_repo.create.assert_not_awaited()
    dispatcher.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_replaces_expired_invitation_with_a_new_token():
    (
        service,
        course,
        _,
        expired_invitation,
        identity,
        invitation_repo,
        _,
        _,
        _,
        iam_repo,
        _,
        dispatcher,
    ) = _setup()
    expired_invitation.expires_at = datetime.now(UTC)
    expired_invitation.token = "expired-token-must-not-be-reused"
    invitation_repo.get_active.return_value = None
    iam_repo.get_user_by_email.return_value = None

    await service.create(
        course.id,
        InvitationCreateDTO(email="learner@example.com", role=MemberRole.STUDENT),
        identity,
    )

    invitation_repo.create.assert_awaited_once()
    replacement = invitation_repo.create.await_args.args[0]
    assert replacement.token != expired_invitation.token
    assert replacement.is_valid
    dispatcher.assert_awaited_once_with(replacement)


@pytest.mark.asyncio
async def test_create_rejects_foreign_organization_before_iam_side_effects():
    args = _setup()
    service, course, _, _, identity, _, _, _, _, iam_repo, org_repo, _ = args
    identity = Identity(
        id=identity.id,
        type=identity.type,
        organization_id=uuid4(),
        permissions=frozenset({INVITE.code}),
    )
    with pytest.raises(PermissionDeniedError):
        await service.create(
            course.id,
            InvitationCreateDTO(email="new@example.com", role=MemberRole.STUDENT),
            identity,
        )
    iam_repo.get_user_by_email.assert_not_awaited()
    org_repo.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_rejects_owner_without_invite_permission_before_side_effects():
    (
        service,
        course,
        _,
        _,
        identity,
        invitation_repo,
        course_repo,
        _,
        _,
        iam_repo,
        org_repo,
        dispatcher,
    ) = _setup()
    identity = Identity(
        id=identity.id,
        type=identity.type,
        organization_id=identity.organization_id,
    )

    with pytest.raises(PermissionDeniedError):
        await service.create(
            course.id,
            InvitationCreateDTO(email="new@example.com", role=MemberRole.STUDENT),
            identity,
        )

    course_repo.lock_for_update.assert_not_awaited()
    iam_repo.get_user_by_email.assert_not_awaited()
    iam_repo.invite_user_in_system.assert_not_awaited()
    org_repo.assert_not_awaited()
    invitation_repo.create.assert_not_awaited()
    dispatcher.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_rejects_member_without_assignable_role_before_side_effects():
    (
        service,
        course,
        _,
        _,
        identity,
        invitation_repo,
        course_repo,
        _,
        member_repo,
        iam_repo,
        org_repo,
        dispatcher,
    ) = _setup()
    course.creator_id = uuid4()
    member_repo.read_with_course_id.return_value = Member(
        role=MemberRole.STUDENT,
        course_id=course.id,
        user_id=identity.id,
    )

    with pytest.raises(PermissionDeniedError):
        await service.create(
            course.id,
            InvitationCreateDTO(email="new@example.com", role=MemberRole.STUDENT),
            identity,
        )

    course_repo.lock_for_update.assert_not_awaited()
    iam_repo.get_user_by_email.assert_not_awaited()
    iam_repo.invite_user_in_system.assert_not_awaited()
    org_repo.assert_not_awaited()
    invitation_repo.create.assert_not_awaited()
    dispatcher.assert_not_awaited()


@pytest.mark.asyncio
async def test_list_invitations_authorizes_through_course_policy():
    service, course, _, _, identity, invitation_repo, _, _, _, _, _, _ = _setup()
    page = MagicMock()
    page.map.return_value = page
    invitation_repo.find_by_course.return_value = page

    result = await service.get_course_invitations(course.id, identity, OffsetPagination())

    assert result is page
    invitation_repo.find_by_course.assert_awaited_once_with(course.id, OffsetPagination())


@pytest.mark.asyncio
async def test_revoke_reauthorizes_after_lock_using_current_member_role():
    (
        service,
        course,
        _,
        invitation,
        identity,
        invitation_repo,
        course_repo,
        _,
        member_repo,
        iam_repo,
        org_repo,
        dispatcher,
    ) = _setup()
    course.creator_id = uuid4()
    member_repo.read_with_course_id.side_effect = [
        Member(role=MemberRole.TEACHER, course_id=course.id, user_id=identity.id),
        Member(role=MemberRole.STUDENT, course_id=course.id, user_id=identity.id),
    ]

    with pytest.raises(PermissionDeniedError):
        await service.revoke_invitation(invitation.id, identity)

    assert member_repo.read_with_course_id.await_count == 2
    course_repo.lock_for_update.assert_awaited_once_with(course.id)
    invitation_repo.delete.assert_not_awaited()
    dispatcher.assert_not_awaited()
    iam_repo.get_user_by_email.assert_not_awaited()
    org_repo.assert_not_awaited()


@pytest.mark.asyncio
async def test_accept_rejects_email_mismatch_and_keeps_invitation_available():
    service, _, _, invitation, identity, _, course_repo, _, member_repo, _, _, dispatcher = (
        _setup()
    )
    identity = Identity(
        id=identity.id,
        type=identity.type,
        organization_id=identity.organization_id,
        email=Email("other@example.com"),
    )
    with pytest.raises(ForbiddenError):
        await service.accept(invitation.token, identity)
    assert not invitation.is_used
    course_repo.lock_for_update.assert_not_awaited()
    member_repo.create.assert_not_awaited()
    dispatcher.assert_not_awaited()


@pytest.mark.asyncio
async def test_revoke_serializes_with_accept_and_refuses_used_invitation():
    (
        service,
        course,
        _,
        invitation,
        identity,
        invitation_repo,
        course_repo,
        _,
        _,
        _,
        _,
        dispatcher,
    ) = _setup()
    invitation.is_used = True
    with pytest.raises(InvalidStateError):
        await service.revoke_invitation(invitation.id, identity)
    course_repo.lock_for_update.assert_awaited_once_with(course.id)
    invitation_repo.delete.assert_not_awaited()
    dispatcher.assert_not_awaited()


@pytest.mark.asyncio
async def test_accept_rejects_duplicate_member_without_consuming_invitation():
    service, _, _, invitation, identity, _, _, _, member_repo, _, _, dispatcher = _setup()
    member_repo.exists.return_value = True
    with pytest.raises(AlreadyExistsError):
        await service.accept(invitation.token, identity)
    assert not invitation.is_used
    member_repo.create.assert_not_awaited()
    dispatcher.assert_not_awaited()


@pytest.mark.asyncio
async def test_accept_repository_failure_does_not_consume_invitation_or_dispatch():
    service, _, _, invitation, identity, invitation_repo, _, _, member_repo, _, _, dispatcher = (
        _setup()
    )
    member_repo.create.side_effect = RuntimeError("write failure")
    with pytest.raises(RuntimeError, match="write failure"):
        await service.accept(invitation.token, identity)
    assert not invitation.is_used
    invitation_repo.update.assert_not_awaited()
    dispatcher.assert_not_awaited()
    service.session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_accept_invitation_update_failure_rolls_back_before_dispatch():
    service, _, _, invitation, identity, invitation_repo, _, _, member_repo, _, _, dispatcher = (
        _setup()
    )
    invitation_repo.update.side_effect = RuntimeError("invitation update failed")
    with pytest.raises(RuntimeError, match="invitation update failed"):
        await service.accept(invitation.token, identity)
    assert invitation_repo.update.await_args.args[0].is_used
    assert invitation_repo.update.await_args.args[0].used_at is not None
    dispatcher.assert_not_awaited()
    service.session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_accept_cancellation_rolls_back_and_does_not_dispatch():
    service, _, _, invitation, identity, invitation_repo, _, _, member_repo, _, _, dispatcher = (
        _setup()
    )
    member_repo.create.side_effect = asyncio.CancelledError
    with pytest.raises(asyncio.CancelledError):
        await service.accept(invitation.token, identity)
    assert not invitation.is_used
    invitation_repo.update.assert_not_awaited()
    dispatcher.assert_not_awaited()
    service.session.rollback.assert_awaited_once()
