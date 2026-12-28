import asyncio
import importlib
import sys
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from ddf.application.exceptions import AlreadyExistsError
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.courses.domain.catalog.entities import Course, CourseVersion
from src.courses.domain.catalog.enums import (
    CourseEnrollmentMode,
    CourseVersionStatus,
    CourseVisibility,
    DifficultyLevel,
)
from src.courses.domain.enrollment.entities import Member
from src.courses.domain.enrollment.vo import MemberRole
from src.iam.application.dtos import Identity, IdentityType
from src.shared.domain.exceptions import ForbiddenError

_api_harness = importlib.import_module("test_course_versioning_api")
_HARNESS = _api_harness._HARNESS
router = _api_harness.ENROLLMENT_ROUTER
_member_provider = _api_harness._member_provider
_repo_provider = _api_harness._repo_provider
_version_repo_provider = _api_harness._version_repo_provider
_session_provider = _api_harness._session_provider
get_current_identity = _HARNESS[-2]
setup_exception_handlers = _HARNESS[-1]
member_dependencies = importlib.import_module("src.courses.api.dependencies.enrollment.member")
sign_course = member_dependencies.sign_course


def test_permissions_resolve_member_role_by_course_id():
    course_id, user_id, version_id, course, _, members, _, versions, _, identity = _setup()
    versions.read_course_ownership.return_value = (course_id, course.creator_id, version_id)
    versions.read_course_organization_id.return_value = identity.organization_id
    members.read_role.return_value = MemberRole.MEMBER

    asyncio.run(member_dependencies.get_course_permissions(version_id, identity, versions, members))

    versions.read_course_ownership.assert_awaited_once_with(version_id)
    members.read_role.assert_awaited_once_with(user_id, course_id)


def test_permissions_endpoint_uses_one_path_version_id_without_uid_query():

    route = next(
        route
        for route in router.routes
        if getattr(route, "path", None) == "/members/{uid}/permissions"
    )


    def dependencies(dependant):
        yield dependant
        for child in dependant.dependencies:
            yield from dependencies(child)

    path_names = {
        field.name
        for dependant in dependencies(route.dependant)
        for field in dependant.path_params
    }
    query_names = {
        field.name
        for dependant in dependencies(route.dependant)
        for field in dependant.query_params
    }
    assert "uid" in path_names
    assert "uid" not in query_names


def test_enroll_http_endpoint_returns_created_member():
    args = _setup()
    course_id, _, version_id, _, _, member_repo, course_repo, version_repo, session, identity = (
        args
    )
    app = FastAPI()
    setup_exception_handlers(app)
    app.include_router(router)
    app.dependency_overrides[_member_provider] = lambda: member_repo
    app.dependency_overrides[_repo_provider] = lambda: course_repo
    app.dependency_overrides[_version_repo_provider] = lambda: version_repo
    app.dependency_overrides[_session_provider] = lambda: session
    app.dependency_overrides[get_current_identity] = lambda: identity

    response = TestClient(app).post(f"/members/{course_id}/enroll")

    assert response.status_code == 201
    assert response.json()["courseId"] == str(course_id)
    assert response.json()["role"] == "student"
    member_repo.create.assert_awaited_once()
    assert member_repo.create.await_args.args[0].course_version_id == version_id
    session.commit.assert_awaited_once()


def test_enroll_http_rejects_foreign_organization_without_writing():
    args = _setup()
    course_id, _, _, _, _, member_repo, course_repo, version_repo, session, identity = args
    identity = Identity(
        id=identity.id,
        type=identity.type,
        organization_id=uuid4(),
    )
    app = FastAPI()
    setup_exception_handlers(app)
    app.include_router(router)
    app.dependency_overrides[_member_provider] = lambda: member_repo
    app.dependency_overrides[_repo_provider] = lambda: course_repo
    app.dependency_overrides[_version_repo_provider] = lambda: version_repo
    app.dependency_overrides[_session_provider] = lambda: session
    app.dependency_overrides[get_current_identity] = lambda: identity

    response = TestClient(app).post(f"/members/{course_id}/enroll")

    assert response.status_code == 403
    member_repo.create.assert_not_awaited()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


def _setup(*, visibility=CourseVisibility.PUBLIC, mode=CourseEnrollmentMode.OPEN):
    course_id = uuid4()
    user_id = uuid4()
    version_id = uuid4()
    organization_id = uuid4()
    course = Course(
        id=course_id,
        creator_id=uuid4(),
        organization_id=organization_id,
        visibility=visibility,
        enrollment_mode=mode,
        published_version_id=version_id,
    )
    version = CourseVersion(
        course_id=course_id,
        version=3,
        title="Published",
        description="",
        difficulty=DifficultyLevel.BEGINNER,
        tags=[],
        course_settings={},
        assignment_settings={},
        status=CourseVersionStatus.PUBLISHED,
    )
    version.id = version_id
    member_repo, course_repo, version_repo, session = (
        AsyncMock(),
        AsyncMock(),
        AsyncMock(),
        AsyncMock(),
    )
    course_repo.lock_for_update.return_value = course
    version_repo.read_for_course.return_value = version
    member_repo.read_with_course_id.return_value = None
    member_repo.exists.return_value = False
    identity = Identity(id=user_id, type=IdentityType.USER, organization_id=organization_id)
    return (
        course_id,
        user_id,
        version_id,
        course,
        version,
        member_repo,
        course_repo,
        version_repo,
        session,
        identity,
    )


@pytest.mark.asyncio
async def test_enrollment_uses_current_published_version_after_course_lock():
    args = _setup()
    (
        course_id,
        user_id,
        version_id,
        _,
        version,
        member_repo,
        course_repo,
        version_repo,
        session,
        identity,
    ) = args

    response = await sign_course(
        member_repo, course_repo, version_repo, session, identity, course_id
    )

    saved = member_repo.create.await_args.args[0]
    assert saved.user_id == user_id
    assert saved.course_id == course_id
    assert saved.course_version_id == version_id
    assert saved.role is MemberRole.STUDENT
    assert response.role is MemberRole.STUDENT
    assert session.commit.await_count == 1
    assert course_repo.lock_for_update.await_count == 1
    assert version_repo.read_for_course.await_args.args == (course_id, version.id)
    member_repo.exists.assert_awaited_once_with(user_id, course_id)


@pytest.mark.asyncio
async def test_enrollment_rejects_foreign_organization_without_writing():
    args = _setup()
    course_id, _, _, _, _, member_repo, course_repo, version_repo, session, identity = args
    identity = Identity(
        id=identity.id,
        type=identity.type,
        organization_id=uuid4(),
    )

    with pytest.raises(ForbiddenError):
        await sign_course(member_repo, course_repo, version_repo, session, identity, course_id)

    version_repo.read_for_course.assert_not_awaited()
    member_repo.read_with_course_id.assert_not_awaited()
    member_repo.create.assert_not_awaited()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_existing_member_retry_keeps_binding_and_results_and_rolls_back():
    args = _setup()
    course_id, user_id, _, _, _, member_repo, course_repo, version_repo, session, identity = args
    previous_version = uuid4()
    existing = Member(
        course_id=course_id,
        user_id=user_id,
        role=MemberRole.STUDENT,
        course_version_id=previous_version,
    )
    member_repo.read_with_course_id.return_value = existing

    with pytest.raises(AlreadyExistsError):
        await sign_course(member_repo, course_repo, version_repo, session, identity, course_id)

    assert existing.course_version_id == previous_version
    member_repo.exists.assert_not_awaited()
    member_repo.create.assert_not_awaited()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_soft_deleted_member_retry_is_rejected_without_create_or_commit():
    args = _setup()
    course_id, _, _, _, _, member_repo, course_repo, version_repo, session, identity = args
    member_repo.read_with_course_id.return_value = None
    member_repo.exists.return_value = True

    with pytest.raises(AlreadyExistsError):
        await sign_course(member_repo, course_repo, version_repo, session, identity, course_id)

    member_repo.read_with_course_id.assert_awaited_once_with(identity.id, course_id)
    member_repo.exists.assert_awaited_once_with(identity.id, course_id)
    member_repo.create.assert_not_awaited()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "course_changes,version_status",
    [
        ({"archived_at": object()}, CourseVersionStatus.PUBLISHED),
        ({"published_version_id": None}, CourseVersionStatus.PUBLISHED),
        ({}, CourseVersionStatus.ARCHIVED),
    ],
)
async def test_enrollment_rejects_archived_or_unpublished_program(course_changes, version_status):
    args = _setup()
    course_id, _, _, course, version, member_repo, course_repo, version_repo, session, identity = (
        args
    )
    for name, value in course_changes.items():
        setattr(course, name, value)
    version.status = version_status

    with pytest.raises(ForbiddenError):
        await sign_course(member_repo, course_repo, version_repo, session, identity, course_id)

    member_repo.create.assert_not_awaited()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "visibility,mode",
    [
        (CourseVisibility.PRIVATE, CourseEnrollmentMode.OPEN),
        (CourseVisibility.PUBLIC, CourseEnrollmentMode.INVITE_ONLY),
    ],
)
async def test_enrollment_rejects_private_or_invite_only_course(visibility, mode):
    args = _setup(visibility=visibility, mode=mode)
    course_id, _, _, _, _, member_repo, course_repo, version_repo, session, identity = args

    with pytest.raises(ForbiddenError):
        await sign_course(member_repo, course_repo, version_repo, session, identity, course_id)

    version_repo.read_for_course.assert_not_awaited()
    member_repo.create.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_enrollment_rolls_back_repository_failure_and_cancellation():
    args = _setup()
    course_id, _, _, _, _, member_repo, course_repo, version_repo, session, identity = args
    member_repo.create.side_effect = RuntimeError("write failed")

    with pytest.raises(RuntimeError, match="write failed"):
        await sign_course(member_repo, course_repo, version_repo, session, identity, course_id)
    session.rollback.assert_awaited_once()

    args = _setup()
    course_id, _, _, _, _, member_repo, course_repo, version_repo, session, identity = args
    member_repo.create.side_effect = asyncio.CancelledError
    with pytest.raises(asyncio.CancelledError):
        await sign_course(member_repo, course_repo, version_repo, session, identity, course_id)
    session.rollback.assert_awaited_once()
    session.commit.assert_not_awaited()
