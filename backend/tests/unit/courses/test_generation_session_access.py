from importlib import import_module
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

_harness = import_module("test_course_versioning_api")

from src.courses.api.generation.v1 import sessions as generation_sessions  # noqa: E402
from src.courses.domain.generation.entities import GenerationSession  # noqa: E402
from src.courses.domain.generation.enums import GenerationStatus  # noqa: E402
from src.courses.domain.permissions.courses import CREATE, UPDATE  # noqa: E402


@pytest.fixture
def generation_client(monkeypatch):
    harness = _harness._HARNESS
    identity_type = harness[10]
    identity_enum = harness[11]
    get_current_identity = harness[12]
    setup_exception_handlers = harness[13]
    app = FastAPI()
    setup_exception_handlers(app)
    app.include_router(generation_sessions.router)

    repo = AsyncMock()
    session = AsyncMock()
    current_identity = {
        "value": identity_type(
            id=uuid4(),
            type=identity_enum.USER,
            organization_id=uuid4(),
            permissions=frozenset(),
            roles=frozenset(),
        )
    }
    app.dependency_overrides[_harness._repo_provider] = lambda: repo
    app.dependency_overrides[_harness._session_provider] = lambda: session
    app.dependency_overrides[get_current_identity] = lambda: current_identity["value"]
    monkeypatch.setattr(generation_sessions.cancellation_backend, "cancel", AsyncMock())

    def transition(_key, *, from_statuses, to_status):
        repo.read_with_generation_key.return_value.status = to_status
        return True

    repo.transition.side_effect = transition

    with TestClient(app) as client:
        yield client, repo, session, current_identity, app


@pytest.mark.parametrize("permission", [CREATE.code, UPDATE.code, None])
def test_creator_can_read_and_cancel_own_session(generation_client, permission):
    client, repo, session, current_identity, _app = generation_client
    identity_type = _harness._HARNESS[10]
    identity_enum = _harness._HARNESS[11]
    identity = identity_type(
        id=current_identity["value"].id,
        type=identity_enum.USER,
        organization_id=uuid4(),
        permissions=frozenset({permission} if permission else set()),
        roles=frozenset(),
    )
    current_identity["value"] = identity
    generation_session = GenerationSession(
        creator_id=identity.id,
        generation_key="generation-key",
        status=GenerationStatus.PENDING,
    )
    repo.read_with_generation_key.return_value = generation_session
    repo.transition.return_value = True

    response = client.get("/generation-sessions/generation-key")
    assert response.status_code == 200, response.text
    assert response.json()["creatorId"] == str(identity.id)

    response = client.post("/generation-sessions/generation-key/cancel")
    assert response.status_code == 202, response.text
    assert response.json()["status"] == GenerationStatus.CANCELLED
    repo.transition.assert_awaited_once_with(
        "generation-key",
        from_statuses={GenerationStatus.PENDING},
        to_status=GenerationStatus.CANCELLED,
    )
    session.commit.assert_awaited_once()


def test_foreign_session_is_denied_for_read_and_cancel(generation_client):
    client, repo, session, _identity, _app = generation_client
    repo.read_with_generation_key.return_value = GenerationSession(
        creator_id=uuid4(),
        generation_key="foreign-key",
        status=GenerationStatus.PENDING,
    )

    assert client.get("/generation-sessions/foreign-key").status_code == 403
    assert client.post("/generation-sessions/foreign-key/cancel").status_code == 403
    repo.transition.assert_not_awaited()
    session.commit.assert_not_awaited()


def test_generation_routes_require_authenticated_identity(generation_client):
    client, repo, _session, _identity, app = generation_client
    get_current_identity = _harness._HARNESS[12]
    app.dependency_overrides.pop(get_current_identity)

    assert client.get("/generation-sessions/generation-key").status_code == 401
    assert client.post("/generation-sessions/generation-key/cancel").status_code == 401
    repo.read_with_generation_key.assert_not_awaited()


def test_missing_generation_session_returns_backend_not_found(generation_client):
    client, repo, _session, _identity, _app = generation_client
    repo.read_with_generation_key.return_value = None

    assert client.get("/generation-sessions/missing").status_code == 404
    assert client.post("/generation-sessions/missing/cancel").status_code == 404
