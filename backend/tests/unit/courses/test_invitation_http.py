"""HTTP contract checks for real invitation routes and InvitationService."""

from typing import Annotated, Any

import sys
from types import ModuleType
from uuid import uuid4

from ddf.domain.vo import Email
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from test_course_versioning_api import _HARNESS


async def _service_provider():
    raise AssertionError("dependency override must provide InvitationService")


services = ModuleType("src.courses.api.dependencies.services")
services.InvitationServiceDep = Annotated[Any, Depends(_service_provider)]
sys.modules[services.__name__] = services

import test_invitation_service as _service_test

from src.courses.api.enrollment.v1.invitations import router
from src.iam.dependencies.identity import get_current_identity


def _client(service, identity):
    app = FastAPI()
    _HARNESS[-1](app)
    app.include_router(router)
    app.dependency_overrides[_service_provider] = lambda: service
    app.dependency_overrides[get_current_identity] = lambda: identity
    return TestClient(app)


def test_create_invitation_http_with_real_service_returns_created():
    service, course, version, _, identity, invitation_repo, _, version_repo, _, iam_repo, _, _ = (
        _service_test._setup()
    )
    iam_repo.get_user_by_email.return_value = None
    version_repo.read.return_value = version
    client = _client(service, identity)
    response = client.post(
        f"/courses/invitations/{course.id}",
        json={"email": "new@example.com", "role": "member"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["courseId"] == str(course.id)
    invitation_repo.create.assert_awaited_once()
    client.close()


def test_accept_invitation_http_with_real_service_returns_member():
    (
        service,
        _,
        version,
        invitation,
        identity,
        invitation_repo,
        _,
        _,
        member_repo,
        _,
        _,
        dispatcher,
    ) = _service_test._setup()
    client = _client(service, identity)
    response = client.post(f"/courses/invitations/accept/{invitation.token}")
    assert response.status_code == 201
    assert response.json()["courseId"] == str(invitation.course_id)
    assert member_repo.create.await_args.args[0].course_version_id == version.id
    invitation_repo.update.assert_awaited_once_with(invitation)
    dispatcher.assert_awaited_once()
    client.close()


def test_accept_http_wrong_email_does_not_consume_invitation():
    service, _, _, invitation, identity, invitation_repo, _, _, member_repo, _, _, dispatcher = (
        _service_test._setup()
    )
    identity = _HARNESS[10](
        id=identity.id,
        type=identity.type,
        organization_id=identity.organization_id,
        email=Email("other@example.com"),
    )
    client = _client(service, identity)

    response = client.post(f"/courses/invitations/accept/{invitation.token}")

    assert response.status_code == 403
    assert not invitation.is_used
    invitation_repo.update.assert_not_awaited()
    member_repo.create.assert_not_awaited()
    dispatcher.assert_not_awaited()
    service.session.rollback.assert_awaited_once()
    client.close()


def test_revoke_invitation_http_with_real_service_returns_no_content():
    service, _, _, invitation, identity, invitation_repo, _, _, _, _, _, dispatcher = (
        _service_test._setup()
    )
    client = _client(service, identity)
    response = client.delete(f"/courses/invitations/revoke/{invitation.id}")
    assert response.status_code == 204, response.text
    invitation_repo.delete.assert_awaited_once_with(invitation.id)
    dispatcher.assert_awaited_once_with(invitation)
    client.close()
