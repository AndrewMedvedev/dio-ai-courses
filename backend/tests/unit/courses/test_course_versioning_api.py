"""HTTP tests for real catalog routers in an isolated FastAPI application."""

from __future__ import annotations

from typing import Annotated, Any

import sys
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from ddf.application.dtos import Page
from ddf.application.dtos.pagination import CursorMeta, OffsetMeta
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

_SRC = Path(__file__).resolve().parents[3] / "src"


async def _repo_provider():
    raise AssertionError("dependency override must provide repositories")


async def _version_repo_provider():
    raise AssertionError("dependency override must provide the version repository")


async def _session_provider():
    raise AssertionError("dependency override must provide the session")


async def _dispatcher_provider():
    raise AssertionError("dependency override must provide the event dispatcher")


async def _member_provider():
    raise AssertionError("dependency override must provide the member repository")


async def _lesson_repo_provider():
    raise AssertionError("dependency override must provide the lesson repository")


async def _module_repo_provider():
    raise AssertionError("dependency override must provide the module repository")


def _namespace(name: str, relative_path: str) -> ModuleType:
    module = ModuleType(name)
    module.__path__ = [str(_SRC / relative_path)]
    module.__package__ = name
    sys.modules[name] = module
    return module


def _install_isolated_imports():
    before = {
        name: module
        for name, module in sys.modules.items()
        if name == "src" or name.startswith("src.")
    }
    if "src" not in sys.modules:
        _namespace("src", "")
    _namespace("src.courses.api", "courses/api")
    _namespace("src.courses.api.catalog", "courses/api/catalog")
    _namespace("src.courses.api.catalog.v1", "courses/api/catalog/v1")
    _namespace("src.courses.api.dependencies", "courses/api/dependencies")
    _namespace("src.courses.api.dependencies.catalog", "courses/api/dependencies/catalog")
    _namespace("src.courses.api.enrollment", "courses/api/enrollment")
    _namespace("src.courses.api.enrollment.v1", "courses/api/enrollment/v1")

    from fastapi import Depends as Dependency

    repos = ModuleType("src.courses.api.dependencies.repos")
    repos.get_course_repo = _repo_provider
    repos.get_course_version_repo = _version_repo_provider
    repos.get_member_repo = _member_provider
    repos.get_theory_session_repo = _repo_provider
    repos.get_lesson_repo = _lesson_repo_provider
    repos.get_module_repo = _module_repo_provider
    repos.CourseRepoDep = Annotated[Any, Dependency(_repo_provider)]
    repos.CourseVersionRepoDep = Annotated[Any, Dependency(_version_repo_provider)]
    repos.MemberRepoDep = Annotated[Any, Dependency(_member_provider)]
    repos.TheorySessionRepoDep = Annotated[Any, Dependency(_repo_provider)]
    for alias in (
        "AssignmentRepoDep",
        "AttemptRepoDep",
        "CourseProgressRepoDep",
        "EvaluationRepoDep",
        "InvitationRepoDep",
        "LessonProgressRepoDep",
        "LessonRepoDep",
        "ModuleProgressRepoDep",
        "ModuleRepoDep",
        "VersionRepoDep",
    ):
        setattr(repos, alias, Annotated[Any, Dependency(_repo_provider)])
    repos.LessonRepoDep = Annotated[Any, Dependency(_lesson_repo_provider)]
    repos.ModuleRepoDep = Annotated[Any, Dependency(_module_repo_provider)]
    repos.get_module_repo = _module_repo_provider
    repos.get_member_repo = _member_provider
    repos.get_generation_session_repo = _repo_provider
    repos.GenerationSessionRepoDep = Annotated[Any, Dependency(_repo_provider)]
    repos.UnitRepoDep = Annotated[Any, Dependency(_repo_provider)]
    sys.modules[repos.__name__] = repos

    shared_dependencies = ModuleType("src.shared.dependencies")
    shared_dependencies.__path__ = []
    shared_dependencies.DBSession = Annotated[AsyncSession, Dependency(_session_provider)]
    database_dependencies = ModuleType("src.shared.dependencies.database")
    database_dependencies.DBSession = shared_dependencies.DBSession
    sys.modules[database_dependencies.__name__] = database_dependencies
    shared_dependencies.EventDispatcherDep = Annotated[Any, Dependency(_dispatcher_provider)]
    shared_dependencies.EventPublisherDep = Annotated[Any, Dependency(_session_provider)]
    sys.modules[shared_dependencies.__name__] = shared_dependencies

    learning_services = ModuleType("src.courses.api.dependencies.services")

    async def _unexpected_progress(*args, **kwargs):
        raise AssertionError("Progress services are outside the learning structure HTTP test")

    learning_services.get_progress = _unexpected_progress

    async def _unexpected_basic_info(*args, **kwargs):
        raise AssertionError("Basic info is outside the course versioning HTTP test")

    learning_services.get_basic_info = _unexpected_basic_info
    sys.modules[learning_services.__name__] = learning_services
    for package_name, package_path in (
        ("src.courses.api.learning", _SRC / "courses" / "api" / "learning"),
        ("src.courses.api.learning.v1", _SRC / "courses" / "api" / "learning" / "v1"),
    ):
        package = ModuleType(package_name)
        package.__path__ = [str(package_path)]
        package.__package__ = package_name
        sys.modules[package_name] = package

    from fastapi import APIRouter

    from src.courses.api.catalog.v1.course import router as course_router
    from src.courses.api.catalog.v1.lesson import router as lesson_router
    from src.courses.api.catalog.v1.module import router as module_router
    from src.courses.api.catalog.v1.version import router as versions_router
    from src.courses.api.dependencies.learning.lesson_progress import (
        create as lesson_progress_create,
    )
    from src.courses.api.enrollment.v1.members import router as enrollment_router
    from src.courses.api.learning.v1.course import learning_router as learning_program_router
    from src.courses.api.learning.v1.course import router as learning_course_router
    from src.courses.api.learning.v1.lesson import router as learning_lesson_router
    from src.courses.api.learning.v1.theory_session import router as theory_session_router

    learning_progress_router = APIRouter(prefix="/progress")
    learning_progress_router.include_router(learning_course_router)
    learning_progress_router.include_router(learning_lesson_router)
    learning_v1_router = APIRouter()
    learning_v1_router.include_router(learning_progress_router)
    learning_v1_router.include_router(learning_program_router)

    global \
        MATERIAL_ROUTERS, \
        COURSE_ROUTER, \
        ENROLLMENT_ROUTER, \
        LEARNING_COURSE_ROUTER, \
        LEARNING_V1_ROUTER
    global \
        THEORY_SESSION_ROUTER, \
        THEORY_READ_PERMISSION, \
        COURSE_READ_PERMISSION, \
        LESSON_PROGRESS_CREATE, \
        NAVIGATION_POLICY
    COURSE_ROUTER = course_router
    MATERIAL_ROUTERS = (lesson_router, module_router)
    ENROLLMENT_ROUTER = enrollment_router
    LEARNING_COURSE_ROUTER = learning_program_router
    LEARNING_V1_ROUTER = learning_v1_router
    THEORY_SESSION_ROUTER = theory_session_router
    LESSON_PROGRESS_CREATE = lesson_progress_create
    import src.courses.application.learning.policies
    from src.courses.application.catalog.enums import NavigationPolicy

    NAVIGATION_POLICY = NavigationPolicy
    from src.courses.domain.catalog.entities import Course, CourseVersion
    from src.courses.domain.catalog.enums import CourseVersionStatus, DifficultyLevel
    from src.courses.domain.enrollment.vo import MemberRole
    from src.courses.domain.permissions.courses import CREATE, UPDATE
    from src.courses.domain.permissions.courses import READ as COURSE_READ_PERMISSION
    from src.courses.domain.permissions.theory_session import READ as THEORY_READ_PERMISSION
    from src.iam.application.dtos import Identity, IdentityType
    from src.iam.dependencies.identity import get_current_identity
    from src.shared.api.exception_handler import setup_exception_handlers

    return (
        before,
        course_router,
        versions_router,
        Course,
        CourseVersion,
        CourseVersionStatus,
        DifficultyLevel,
        MemberRole,
        CREATE,
        UPDATE,
        Identity,
        IdentityType,
        get_current_identity,
        setup_exception_handlers,
    )


_HARNESS = _install_isolated_imports()
MATERIAL_ROUTERS = MATERIAL_ROUTERS


@pytest.fixture
def api_client():
    (
        _before,
        course_router,
        versions_router,
        Course,
        CourseVersion,
        CourseVersionStatus,
        DifficultyLevel,
        MemberRole,
        CREATE,
        UPDATE,
        Identity,
        IdentityType,
        get_current_identity,
        setup_exception_handlers,
    ) = _HARNESS
    app = FastAPI()
    setup_exception_handlers(app)
    app.include_router(course_router)
    app.include_router(versions_router)
    app.include_router(ENROLLMENT_ROUTER)
    app.include_router(THEORY_SESSION_ROUTER)
    app.include_router(LEARNING_V1_ROUTER)

    course_repo, version_repo, member_repo, session = (
        AsyncMock(),
        AsyncMock(),
        AsyncMock(),
        AsyncMock(),
    )
    lesson_repo, module_repo = AsyncMock(), AsyncMock()
    org_id = uuid4()
    identity = Identity(
        id=uuid4(),
        type=IdentityType.USER,
        organization_id=org_id,
        permissions=frozenset({CREATE.code, UPDATE.code}),
        roles=frozenset(),
    )
    identity_holder = {"value": identity}
    app.dependency_overrides[_repo_provider] = lambda: course_repo
    app.dependency_overrides[_version_repo_provider] = lambda: version_repo
    app.dependency_overrides[_member_provider] = lambda: member_repo
    app.dependency_overrides[_lesson_repo_provider] = lambda: lesson_repo
    app.dependency_overrides[_module_repo_provider] = lambda: module_repo
    app.dependency_overrides[_session_provider] = lambda: session
    app.dependency_overrides[_dispatcher_provider] = lambda: session
    app.dependency_overrides[get_current_identity] = lambda: identity_holder["value"]
    client = TestClient(app)
    context = {
        "client": client,
        "course_repo": course_repo,
        "version_repo": version_repo,
        "member_repo": member_repo,
        "lesson_repo": lesson_repo,
        "module_repo": module_repo,
        "session": session,
        "identity": identity,
        "identity_holder": identity_holder,
        "Course": Course,
        "CourseVersion": CourseVersion,
        "CourseVersionStatus": CourseVersionStatus,
        "DifficultyLevel": DifficultyLevel,
        "MemberRole": MemberRole,
        "CREATE": CREATE,
        "UPDATE": UPDATE,
        "Identity": Identity,
        "IdentityType": IdentityType,
    }
    try:
        yield context
    finally:
        client.close()


def _authorize_course(context, course_id):
    course_repo = context["course_repo"]
    member_repo = context["member_repo"]
    identity = context["identity_holder"]["value"]
    course_repo.read_course_ownership.return_value = (course_id, identity.id, None)
    course_repo.read_course_organization_id.return_value = identity.organization_id
    member_repo.read_role.return_value = context["MemberRole"].TEACHER


def _version(context, course_id, version_id, status=None, **changes):
    return context["CourseVersion"](
        id=version_id,
        course_id=course_id,
        version=1,
        title="Old title",
        description="Old description",
        difficulty=context["DifficultyLevel"].BEGINNER,
        tags=["old"],
        image_id="image-id",
        learning_objectives=["old objective"],
        course_settings={"navigation_policy": "free"},
        assignment_settings={"practice_enabled": True},
        changelog="old changelog",
        status=status or context["CourseVersionStatus"].DRAFT,
        **changes,
    )


def _set_update_version(context, course_id, version, *, archived_course=False):
    context["course_repo"].lock_for_update.return_value = context["Course"](
        creator_id=context["identity"].id,
        organization_id=context["identity"].organization_id,
        deleted_at=__import__("datetime").datetime.now() if archived_course else None,
    )
    context["version_repo"].lock_for_update.return_value = version
    _authorize_course(context, course_id)


def test_public_search_returns_published_metadata_without_replacing_course_id(api_client):
    course_id, version_id = uuid4(), uuid4()
    now = datetime.now(UTC)
    api_client["course_repo"].find.return_value = Page(
        items=[
            SimpleNamespace(
                id=course_id,
                created_at=now,
                updated_at=now,
                popularity=2,
                creator_id=uuid4(),
                organization_id=uuid4(),
                visibility="public",
                enrollment_mode="open",
                archived_at=None,
                published_version_id=version_id,
            )
        ],
        meta=OffsetMeta(page=3, size=7, total=15, pages=3, has_next=False, has_prev=True),
    )
    api_client["course_repo"].read_public_version_metadata.return_value = {
        version_id: {
            "title": "Published title",
            "description": "Published description",
            "difficulty": "advanced",
            "tags": ["current"],
            "image_url": None,
            "learning_objectives": ["current objective"],
            "version": 2,
        }
    }

    response = api_client["client"].post(
        "/courses/search", json={"type": "offset", "page": 3, "size": 7}
    )

    assert response.status_code == 200, response.text
    result = response.json()["items"][0]
    assert response.json()["meta"]["page"] == 3
    assert response.json()["meta"]["size"] == 7
    api_client["course_repo"].find.assert_awaited_once()
    pagination, _ = api_client["course_repo"].find.await_args.args
    assert pagination.page == 3 and pagination.size == 7
    assert result["id"] == str(course_id)
    assert result["publishedVersionId"] == str(version_id)
    assert result["title"] == "Published title" and result["tags"] == ["current"]


def test_teacher_progress_http_is_accessible_to_course_manager_and_denied_to_student(api_client):
    course_id = uuid4()
    _authorize_course(api_client, course_id)
    api_client["course_repo"].find_by_course.return_value = Page(
        items=[], meta=CursorMeta(size=10, has_next=False)
    )

    response = api_client["client"].get(f"/progress/courses/{course_id}/students")
    assert response.status_code == 200, response.text
    api_client["course_repo"].find_by_course.assert_awaited_once()
    assert api_client["course_repo"].find_by_course.await_args.args[0] == course_id

    api_client["course_repo"].find_by_course.reset_mock()
    identity = api_client["identity_holder"]["value"]
    api_client["identity_holder"]["value"] = api_client["Identity"](
        id=identity.id,
        type=identity.type,
        organization_id=identity.organization_id,
        permissions=frozenset(),
        roles=frozenset({"student"}),
    )
    denied = api_client["client"].get(f"/progress/courses/{course_id}/students")
    assert denied.status_code == 403
    api_client["course_repo"].find_by_course.assert_not_awaited()


def test_public_search_passes_catalog_filters_to_repository(api_client):
    api_client["course_repo"].find.return_value = Page(
        items=[],
        meta=OffsetMeta(page=1, size=10, total=0, pages=0, has_next=False, has_prev=False),
    )

    response = api_client["client"].post(
        "/courses/search?search=python&sort=title:asc&tags=logic&tags=python&difficulty=advanced",
        json={"type": "offset", "page": 1, "size": 10},
    )

    assert response.status_code == 200, response.text
    api_client["course_repo"].find.assert_awaited_once()
    pagination, filters = api_client["course_repo"].find.await_args.args
    assert pagination.page == 1 and pagination.size == 10
    assert filters.search == "python" and filters.sort == "title:asc"
    assert filters.tags == ["logic", "python"]
    assert filters.difficulty.value == "advanced"


def test_create_course_http_uses_real_route_service_and_response(api_client):
    response = api_client["client"].post(
        "/courses", json={"title": "Manual", "description": "Description"}
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["version"] == 1
    assert payload["versionStatus"] == api_client["CourseVersionStatus"].DRAFT.value
    created_course = api_client["course_repo"].create.await_args.args[0]
    created_version = api_client["version_repo"].create.await_args.args[0]
    assert created_course.creator_id == api_client["identity"].id
    assert created_course.organization_id == api_client["identity"].organization_id
    assert created_course.published_version_id is None
    assert created_version.course_id == created_course.id
    assert created_version.version == 1
    assert created_version.status is api_client["CourseVersionStatus"].DRAFT
    api_client["session"].commit.assert_awaited_once()


def test_create_empty_version_http_returns_201_and_enforces_current_course_access(api_client):
    course_id = uuid4()
    _authorize_course(api_client, course_id)
    api_client["course_repo"].lock_for_update.return_value = api_client["Course"](
        creator_id=api_client["identity"].id,
        organization_id=api_client["identity"].organization_id,
    )
    api_client["version_repo"].working.return_value = None
    api_client["version_repo"].next_number.return_value = 2

    response = api_client["client"].post(
        f"/courses/{course_id}/versions", json={"title": "Second", "description": "Blank"}
    )

    assert response.status_code == 201
    assert response.json()["version"] == 2
    assert response.json()["status"] == api_client["CourseVersionStatus"].DRAFT.value
    api_client["version_repo"].create.assert_awaited_once()
    api_client["session"].commit.assert_awaited_once()


@pytest.mark.parametrize("operation", ["availability", "archive"])
def test_course_write_rolls_back_when_cancelled_after_update(operation):
    import asyncio

    course_module = COURSE_ROUTER
    endpoints = {route.endpoint.__name__: route.endpoint for route in course_module.routes}
    archive_course = endpoints["archive_course"]
    update_course_settings = endpoints["update_course_settings"]

    class FakeCourse:
        archived_at = None
        visibility = "private"
        enrollment_mode = "open"

        def change_visibility(self, value):
            self.visibility = value

        def change_enrollment_mode(self, value):
            self.enrollment_mode = value

        def archive(self, value):
            self.archived_at = value

    async def run():
        repo, session = AsyncMock(), AsyncMock()
        course = FakeCourse()
        repo.lock_for_update.return_value = course
        repo.update.side_effect = asyncio.CancelledError()
        with pytest.raises(asyncio.CancelledError):
            if operation == "availability":
                await update_course_settings(
                    uuid4(),
                    SimpleNamespace(visibility="public", enrollment_mode=None),
                    repo,
                    session,
                )
            else:
                await archive_course(uuid4(), repo, session)
        repo.update.assert_awaited_once_with(course)
        session.commit.assert_not_awaited()
        session.rollback.assert_awaited_once()
        repo.update.side_effect = None
        if operation == "availability":
            await update_course_settings(
                uuid4(), SimpleNamespace(visibility="public", enrollment_mode=None), repo, session
            )
        else:
            await archive_course(uuid4(), repo, session)
        session.commit.assert_awaited_once()

    asyncio.run(run())


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"visibility": "public"}, {"visibility": "public", "enrollmentMode": "open"}),
        (
            {"enrollmentMode": "invite_only"},
            {"visibility": "private", "enrollmentMode": "invite_only"},
        ),
    ],
)
def test_course_availability_http_patch_needs_no_draft_and_keeps_version_settings(
    api_client, body, expected
):
    course_id = uuid4()
    course = api_client["Course"](
        creator_id=api_client["identity"].id,
        organization_id=api_client["identity"].organization_id,
    )

    api_client["course_repo"].lock_for_update.return_value = course
    _authorize_course(api_client, course_id)

    response = api_client["client"].patch(f"/courses/{course_id}/settings", json=body)

    assert response.status_code == 200
    assert response.json() == expected
    api_client["course_repo"].update.assert_awaited_once_with(course)
    api_client["version_repo"].lock_for_update.assert_not_awaited()
    api_client["session"].commit.assert_awaited_once()


def test_course_availability_http_rejects_null_and_unknown_fields_without_write(api_client):
    course_id = uuid4()
    _authorize_course(api_client, course_id)
    for payload in ({"visibility": None}, {"mentorEnabled": False}):
        response = api_client["client"].patch(f"/courses/{course_id}/settings", json=payload)
        assert response.status_code == 422
    api_client["course_repo"].update.assert_not_awaited()
    api_client["session"].commit.assert_not_awaited()


@pytest.mark.parametrize(
    ("settings_field", "settings_value"),
    [
        ("courseSettings", {}),
        ("courseSettings", {"mentorEnabled": False}),
        ("assignmentSettings", {}),
        ("assignmentSettings", {"poolSize": 0}),
    ],
)
@pytest.mark.parametrize("copy_settings", [None, True, False])
def test_copy_source_http_rejects_explicit_settings_without_side_effects(
    api_client, settings_field, copy_settings, settings_value
):
    course_id = uuid4()
    _authorize_course(api_client, course_id)
    api_client["course_repo"].lock_for_update.return_value = api_client["Course"](
        creator_id=api_client["identity"].id,
        organization_id=api_client["identity"].organization_id,
    )
    body = {"sourceVersionId": str(uuid4()), settings_field: settings_value}
    if copy_settings is not None:
        body["copySettings"] = copy_settings

    response = api_client["client"].post(f"/courses/{course_id}/versions", json=body)

    assert response.status_code == 400
    assert "Settings cannot be supplied" in response.json()["error"]["message"]
    api_client["version_repo"].create.assert_not_awaited()
    api_client["version_repo"].clone_structure.assert_not_awaited()
    api_client["session"].commit.assert_not_awaited()


def test_settings_get_endpoints_return_actual_course_and_version_values(api_client):
    course_id, version_id = uuid4(), uuid4()
    course = api_client["Course"](
        creator_id=api_client["identity"].id,
        organization_id=api_client["identity"].organization_id,
    )
    version = _version(api_client, course_id, version_id)
    version.course_settings = {
        "navigation_policy": "sequential",
        "completion_policy": "all_lessons",
        "mentor_enabled": False,
    }
    version.assignment_settings = {
        "creation_policy": "teacher_only",
        "evaluation_policy": "hybrid",
        "auto_generate_missing": False,
        "practice_enabled": True,
        "tests_enabled": False,
        "pool_size": 0,
    }
    _authorize_course(api_client, course_id)
    api_client["course_repo"].read.return_value = course
    api_client["version_repo"].read_for_course.return_value = version

    course_response = api_client["client"].get(f"/courses/{course_id}/settings")
    course_settings_response = api_client["client"].get(
        f"/courses/{course_id}/versions/{version_id}/settings"
    )
    assignment_response = api_client["client"].get(
        f"/courses/{course_id}/versions/{version_id}/assignment-settings"
    )
    version_response = api_client["client"].get(f"/courses/{course_id}/versions/{version_id}")

    assert course_response.status_code == 200
    assert course_response.json() == {"visibility": "private", "enrollmentMode": "open"}
    assert course_settings_response.status_code == 200
    assert course_settings_response.json()["navigationPolicy"] == "sequential"
    assert course_settings_response.json()["mentorEnabled"] is False
    assert assignment_response.status_code == 200
    assert assignment_response.json()["testsEnabled"] is False
    assert assignment_response.json()["poolSize"] == 0
    assert version_response.status_code == 200
    assert version_response.json()["courseSettings"]["mentor_enabled"] is False


def test_settings_http_patch_updates_each_route_and_preserves_siblings(api_client):
    course_id, version_id = uuid4(), uuid4()
    version = _version(api_client, course_id, version_id)
    version.course_settings = {
        "navigation_policy": "free",
        "completion_policy": "all_lessons",
        "mentor_enabled": True,
    }
    version.assignment_settings = {
        "creation_policy": "teacher_only",
        "evaluation_policy": "teacher_only",
        "auto_generate_missing": False,
        "practice_enabled": True,
        "tests_enabled": True,
        "pool_size": 2,
    }
    _set_update_version(api_client, course_id, version)

    navigation = api_client["client"].patch(
        f"/courses/{course_id}/versions/{version_id}/settings",
        json={"navigationPolicy": "sequential"},
    )
    mentor = api_client["client"].patch(
        f"/courses/{course_id}/versions/{version_id}/settings",
        json={"mentorEnabled": False},
    )
    tests = api_client["client"].patch(
        f"/courses/{course_id}/versions/{version_id}/assignment-settings",
        json={"testsEnabled": False},
    )
    generic = api_client["client"].patch(
        f"/courses/{course_id}/versions/{version_id}",
        json={"assignmentSettings": {"poolSize": 0}},
    )

    assert [r.status_code for r in (navigation, mentor, tests, generic)] == [200] * 4
    assert version.course_settings == {
        "navigation_policy": "sequential",
        "completion_policy": "all_lessons",
        "mentor_enabled": False,
    }
    assert version.assignment_settings["tests_enabled"] is False
    assert version.assignment_settings["pool_size"] == 0
    assert version.assignment_settings["practice_enabled"] is True
    assert api_client["version_repo"].update.await_count == 4
    assert api_client["session"].commit.await_count == 4


@pytest.mark.parametrize("status_name", ["PUBLISHED", "ARCHIVED", "IN_GENERATION"])
def test_settings_http_refuses_non_draft_state_without_update_or_commit(api_client, status_name):
    course_id, version_id = uuid4(), uuid4()
    version = _version(
        api_client,
        course_id,
        version_id,
        getattr(api_client["CourseVersionStatus"], status_name),
    )
    _set_update_version(api_client, course_id, version)

    response = api_client["client"].patch(
        f"/courses/{course_id}/versions/{version_id}/settings",
        json={"navigationPolicy": "sequential"},
    )

    assert response.status_code == 400
    api_client["version_repo"].update.assert_not_awaited()
    api_client["session"].commit.assert_not_awaited()


def test_settings_http_rejects_archived_course_and_unrelated_version_pair(api_client):
    course_id, version_id = uuid4(), uuid4()
    version = _version(api_client, course_id, version_id)
    _set_update_version(api_client, course_id, version, archived_course=True)
    response = api_client["client"].patch(
        f"/courses/{course_id}/versions/{version_id}/settings",
        json={"navigationPolicy": "sequential"},
    )
    assert response.status_code == 400
    api_client["version_repo"].update.assert_not_awaited()
    api_client["session"].commit.assert_not_awaited()

    api_client["course_repo"].lock_for_update.return_value = api_client["Course"](
        creator_id=api_client["identity"].id,
        organization_id=api_client["identity"].organization_id,
    )
    api_client["version_repo"].lock_for_update.return_value = None
    response = api_client["client"].patch(
        f"/courses/{course_id}/versions/{version_id}/assignment-settings",
        json={"testsEnabled": False},
    )
    assert response.status_code == 404
    api_client["version_repo"].update.assert_not_awaited()
    api_client["session"].commit.assert_not_awaited()


def test_course_availability_and_v2_settings_leave_published_v1_unchanged(api_client):
    course_id, v1_id, v2_id = uuid4(), uuid4(), uuid4()
    v1 = _version(api_client, course_id, v1_id, api_client["CourseVersionStatus"].PUBLISHED)
    v1.course_settings = {
        "navigation_policy": "free",
        "completion_policy": "all_lessons",
        "mentor_enabled": True,
    }
    v1.assignment_settings = {"tests_enabled": True, "practice_enabled": True, "pool_size": 1}
    v2 = _version(api_client, course_id, v2_id)
    v2.course_settings = {
        "navigation_policy": "free",
        "completion_policy": "all_lessons",
        "mentor_enabled": True,
    }
    v2.assignment_settings = {"tests_enabled": True, "practice_enabled": True, "pool_size": 1}
    _set_update_version(api_client, course_id, v2)

    changed_program = api_client["client"].patch(
        f"/courses/{course_id}/versions/{v2_id}/settings",
        json={"navigationPolicy": "sequential"},
    )
    course = api_client["course_repo"].lock_for_update.return_value
    changed_availability = api_client["client"].patch(
        f"/courses/{course_id}/settings", json={"visibility": "public"}
    )

    assert changed_program.status_code == 200
    assert changed_availability.status_code == 200
    assert v2.course_settings["navigation_policy"] == "sequential"
    assert v1.course_settings["navigation_policy"] == "free"
    assert v1.assignment_settings["tests_enabled"] is True
    assert v2.assignment_settings["tests_enabled"] is True
    assert course.visibility.value == "public"


def test_settings_http_permission_and_foreign_organization_denials(api_client):
    course_id, version_id = uuid4(), uuid4()
    version = _version(api_client, course_id, version_id)
    _set_update_version(api_client, course_id, version)
    original_identity = api_client["identity"]
    api_client["identity_holder"]["value"] = api_client["Identity"](
        id=original_identity.id,
        type=api_client["IdentityType"].USER,
        organization_id=original_identity.organization_id,
        permissions=frozenset(),
        roles=frozenset(),
    )
    response = api_client["client"].patch(
        f"/courses/{course_id}/versions/{version_id}/assignment-settings",
        json={"testsEnabled": False},
    )
    assert response.status_code == 403

    api_client["identity_holder"]["value"] = original_identity
    api_client["course_repo"].read_course_organization_id.return_value = uuid4()
    response = api_client["client"].get(f"/courses/{course_id}/settings")
    assert response.status_code == 403
    api_client["version_repo"].update.assert_not_awaited()
    api_client["session"].commit.assert_not_awaited()


def test_version_settings_http_partial_patch_and_atomic_mixed_rejection(api_client):
    course_id, version_id = uuid4(), uuid4()
    version = _version(api_client, course_id, version_id)
    version.course_settings = {
        "navigation_policy": "free",
        "completion_policy": "all_lessons",
        "mentor_enabled": True,
    }
    version.assignment_settings = {
        "creation_policy": "teacher_only",
        "evaluation_policy": "teacher_only",
        "auto_generate_missing": False,
        "practice_enabled": True,
        "tests_enabled": True,
        "pool_size": 3,
    }
    _set_update_version(api_client, course_id, version)

    response = api_client["client"].patch(
        f"/courses/{course_id}/versions/{version_id}/assignment-settings",
        json={"practiceEnabled": False, "poolSize": 0},
    )
    assert response.status_code == 200
    assert response.json()["practiceEnabled"] is False
    assert response.json()["poolSize"] == 0
    assert version.assignment_settings["tests_enabled"] is True

    api_client["version_repo"].update.reset_mock()
    api_client["session"].commit.reset_mock()
    response = api_client["client"].patch(
        f"/courses/{course_id}/versions/{version_id}",
        json={"title": "must-not-save", "courseSettings": {"visibility": "public"}},
    )
    assert response.status_code == 422
    assert version.title == "Old title"
    api_client["version_repo"].update.assert_not_awaited()
    api_client["session"].commit.assert_not_awaited()


def test_version_http_rejects_foreign_version_id(api_client):
    course_id, version_id = uuid4(), uuid4()
    _authorize_course(api_client, course_id)
    api_client["version_repo"].read_for_course.return_value = None

    response = api_client["client"].get(f"/courses/{course_id}/versions/{version_id}")

    assert response.status_code == 404
    api_client["version_repo"].read_for_course.assert_awaited_once_with(course_id, version_id)
    assert response.json()["error"]["code"]


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (
            {"title": "Updated"},
            ("Updated", ["old"], "https://image.test/old.png", "old changelog", ["old objective"]),
        ),
        ({"imageUrl": None}, ("Old title", ["old"], None, "old changelog", ["old objective"])),
        (
            {"changelog": None},
            ("Old title", ["old"], "https://image.test/old.png", None, ["old objective"]),
        ),
        (
            {"tags": []},
            ("Old title", [], "https://image.test/old.png", "old changelog", ["old objective"]),
        ),
        (
            {"learningObjectives": []},
            ("Old title", ["old"], "https://image.test/old.png", "old changelog", []),
        ),
    ],
)
def test_patch_draft_http_applies_only_explicit_metadata(api_client, body, expected):
    course_id, version_id = uuid4(), uuid4()
    version = _version(api_client, course_id, version_id)
    _set_update_version(api_client, course_id, version)

    response = api_client["client"].patch(f"/courses/{course_id}/versions/{version_id}", json=body)

    assert response.status_code == 200
    assert (
        version.title,
        version.tags,
        version.image_url,
        version.changelog,
        version.learning_objectives,
    ) == expected
    assert api_client["version_repo"].update.await_args.args[0] is version
    assert api_client["session"].commit.await_count == 1


@pytest.mark.parametrize(
    ("body", "expected_status", "error_key"),
    [
        ({"title": None}, 422, "detail"),
        ({"version": 5}, 422, "detail"),
    ],
)
def test_patch_invalid_or_system_fields_rejected_without_write(
    api_client, body, expected_status, error_key
):
    course_id, version_id = uuid4(), uuid4()
    _set_update_version(api_client, course_id, _version(api_client, course_id, version_id))

    response = api_client["client"].patch(f"/courses/{course_id}/versions/{version_id}", json=body)

    assert response.status_code == expected_status
    assert error_key in response.json()
    api_client["version_repo"].update.assert_not_awaited()
    api_client["session"].commit.assert_not_awaited()


@pytest.mark.parametrize("status_name", ["PUBLISHED", "ARCHIVED", "IN_GENERATION"])
def test_patch_immutable_version_states_returns_controlled_error(api_client, status_name):
    course_id, version_id = uuid4(), uuid4()
    status = getattr(api_client["CourseVersionStatus"], status_name)
    _set_update_version(api_client, course_id, _version(api_client, course_id, version_id, status))

    response = api_client["client"].patch(
        f"/courses/{course_id}/versions/{version_id}", json={"title": "Changed"}
    )

    assert response.status_code == 400
    assert response.json()["error"]["grant"] == "VALIDATION_ERROR"
    api_client["version_repo"].update.assert_not_awaited()
    api_client["session"].commit.assert_not_awaited()


def test_patch_archived_course_and_unrelated_course_version_are_rejected(api_client):
    course_id, version_id = uuid4(), uuid4()
    _set_update_version(
        api_client,
        course_id,
        _version(api_client, course_id, version_id),
        archived_course=True,
    )
    response = api_client["client"].patch(
        f"/courses/{course_id}/versions/{version_id}", json={"title": "Changed"}
    )
    assert response.status_code == 400
    assert response.json()["error"]["grant"] == "VALIDATION_ERROR"
    api_client["version_repo"].update.assert_not_awaited()
    api_client["session"].commit.assert_not_awaited()

    api_client["course_repo"].lock_for_update.return_value = api_client["Course"](
        creator_id=api_client["identity"].id,
        organization_id=api_client["identity"].organization_id,
    )
    api_client["version_repo"].lock_for_update.return_value = None
    response = api_client["client"].patch(
        f"/courses/{course_id}/versions/{version_id}", json={"title": "Changed"}
    )
    assert response.status_code == 404
    api_client["version_repo"].update.assert_not_awaited()
    api_client["session"].commit.assert_not_awaited()


def test_create_version_http_copies_archived_source_with_default_flags(api_client):
    course_id, source_id = uuid4(), uuid4()
    _authorize_course(api_client, course_id)
    api_client["course_repo"].lock_for_update.return_value = api_client["Course"](
        creator_id=api_client["identity"].id,
        organization_id=api_client["identity"].organization_id,
    )
    source = _version(api_client, course_id, source_id, api_client["CourseVersionStatus"].ARCHIVED)
    source.published_at = __import__("datetime").datetime.now(__import__("datetime").UTC)
    source.changelog = "source history"
    api_client["version_repo"].read_for_course.return_value = source
    api_client["version_repo"].working.return_value = None
    api_client["version_repo"].next_number.return_value = 4

    response = api_client["client"].post(
        f"/courses/{course_id}/versions",
        json={"sourceVersionId": str(source_id), "changelog": "new note"},
    )

    assert response.status_code == 201
    copied = api_client["version_repo"].create.await_args.args[0]
    assert copied.id != source.id
    assert copied.version == 4
    assert copied.status is api_client["CourseVersionStatus"].DRAFT
    assert copied.published_at is None
    assert copied.changelog == "new note"
    assert api_client["version_repo"].clone_structure.await_args.kwargs == {
        "copy_modules": True,
        "copy_lessons": True,
        "copy_content": True,
        "copy_assignments": True,
    }


@pytest.mark.parametrize(
    "flags",
    [
        {"copyModules": False, "copyLessons": True},
        {"copyLessons": False, "copyContent": True},
    ],
)
def test_create_version_http_rejects_explicit_copy_parent_conflicts(api_client, flags):
    course_id = uuid4()
    source_id = uuid4()
    _authorize_course(api_client, course_id)
    api_client["course_repo"].lock_for_update.return_value = api_client["Course"](
        creator_id=api_client["identity"].id,
        organization_id=api_client["identity"].organization_id,
    )
    api_client["version_repo"].read_for_course.return_value = _version(
        api_client, course_id, source_id, api_client["CourseVersionStatus"].ARCHIVED
    )
    api_client["version_repo"].working.return_value = None

    response = api_client["client"].post(
        f"/courses/{course_id}/versions",
        json={"sourceVersionId": str(source_id), **flags},
    )

    assert response.status_code == 400
    assert response.json()["error"]["grant"] == "VALIDATION_ERROR"
    api_client["version_repo"].create.assert_not_awaited()
    api_client["version_repo"].clone_structure.assert_not_awaited()
    api_client["session"].commit.assert_not_awaited()


@pytest.mark.parametrize(
    ("body", "expected_message"),
    [
        ({"title": "Second", "description": "D"}, "already exists"),
        (
            {"title": "Second", "description": "D", "copyModules": False},
            "Copy options require a source",
        ),
        (
            {"title": "Second", "description": "D", "sourceVersionId": None, "copyModules": True},
            "Copy options require a source",
        ),
        ({"title": "Only title"}, "Title and description are required"),
    ],
)
def test_create_version_http_state_and_metadata_errors(api_client, body, expected_message):
    course_id = uuid4()
    _authorize_course(api_client, course_id)
    api_client["course_repo"].lock_for_update.return_value = api_client["Course"](
        creator_id=api_client["identity"].id,
        organization_id=api_client["identity"].organization_id,
    )
    api_client["version_repo"].working.return_value = (
        _version(api_client, course_id, uuid4(), api_client["CourseVersionStatus"].DRAFT)
        if expected_message == "already exists"
        else None
    )

    response = api_client["client"].post(f"/courses/{course_id}/versions", json=body)

    assert response.status_code == 400
    assert response.json()["error"]["grant"] == "VALIDATION_ERROR"
    assert expected_message in response.json()["error"]["message"]
    api_client["version_repo"].create.assert_not_awaited()
    api_client["session"].commit.assert_not_awaited()


@pytest.mark.parametrize("blocker", ["IN_GENERATION", "archived_course"])
def test_create_version_http_blocked_by_generation_or_archived_course(api_client, blocker):
    course_id = uuid4()
    _authorize_course(api_client, course_id)
    api_client["course_repo"].lock_for_update.return_value = api_client["Course"](
        creator_id=api_client["identity"].id,
        organization_id=api_client["identity"].organization_id,
        archived_at=__import__("datetime").datetime.now()
        if blocker == "archived_course"
        else None,
    )
    api_client["version_repo"].working.return_value = (
        _version(api_client, course_id, uuid4(), api_client["CourseVersionStatus"].IN_GENERATION)
        if blocker == "IN_GENERATION"
        else None
    )

    response = api_client["client"].post(
        f"/courses/{course_id}/versions", json={"title": "Second", "description": "D"}
    )

    assert response.status_code == 400
    assert response.json()["error"]["grant"] == "VALIDATION_ERROR"
    api_client["version_repo"].create.assert_not_awaited()
    api_client["session"].commit.assert_not_awaited()


@pytest.mark.parametrize(
    ("identity_case", "expected_status"),
    [("foreign_org", 403), ("student", 403), ("no_permission", 403), ("owner", 201)],
)
def test_version_creation_http_authorization(identity_case, expected_status, api_client):
    course_id = uuid4()
    identity = api_client["identity"]
    org_id = identity.organization_id
    permissions = {api_client["UPDATE"].code}
    role = api_client["MemberRole"].TEACHER
    if identity_case == "foreign_org":
        org_id = uuid4()
    elif identity_case == "student":
        role = api_client["MemberRole"].MEMBER
    elif identity_case == "no_permission":
        permissions = set()
    api_client["identity_holder"]["value"] = api_client["Identity"](
        id=identity.id,
        type=api_client["IdentityType"].USER,
        organization_id=org_id,
        permissions=frozenset(permissions),
        roles=frozenset(),
    )
    course_owner_id = uuid4() if identity_case == "student" else identity.id
    api_client["course_repo"].read_course_ownership.return_value = (
        course_id,
        course_owner_id,
        None,
    )
    api_client["course_repo"].read_course_organization_id.return_value = identity.organization_id
    api_client["member_repo"].read_role.return_value = role
    api_client["course_repo"].lock_for_update.return_value = api_client["Course"](
        creator_id=course_owner_id, organization_id=identity.organization_id
    )
    api_client["version_repo"].working.return_value = None
    api_client["version_repo"].next_number.return_value = 2

    response = api_client["client"].post(
        f"/courses/{course_id}/versions", json={"title": "Second", "description": "D"}
    )

    assert response.status_code == expected_status
    if expected_status == 403:
        assert response.json()["error"]["code"]
        api_client["version_repo"].create.assert_not_awaited()
        api_client["session"].commit.assert_not_awaited()
    else:
        assert response.json()["status"] == api_client["CourseVersionStatus"].DRAFT.value


def test_list_versions_http_serializes_page_and_only_version_metadata(api_client):
    course_id = uuid4()
    _authorize_course(api_client, course_id)
    published = _version(
        api_client,
        course_id,
        uuid4(),
        api_client["CourseVersionStatus"].PUBLISHED,
        published_at=__import__("datetime").datetime.fromisoformat("2026-03-04T10:20:30+00:00"),
    )
    draft = _version(api_client, course_id, uuid4())
    published.modules = [object()]
    draft.modules = [object()]
    api_client["version_repo"].list_for_course.return_value = Page(
        items=[draft, published],
        meta=OffsetMeta(page=2, size=1, total=2, pages=2, has_next=False, has_prev=True),
    )

    response = api_client["client"].request(
        "GET", f"/courses/{course_id}/versions", json={"page": 2, "size": 1}
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert len(payload["items"]) == 2
    assert payload["meta"]["page"] == 2
    assert payload["meta"]["size"] == 1
    assert [item["id"] for item in payload["items"]] == [str(draft.id), str(published.id)]
    assert payload["items"][1]["publishedAt"] == "2026-03-04T10:20:30Z"
    assert all("modules" not in item and "lessons" not in item for item in payload["items"])
    assert all("contentBlocks" not in item for item in payload["items"])
    args = api_client["version_repo"].list_for_course.await_args.args
    assert args[0] == course_id
    assert args[1].page == 2
    assert args[1].size == 1


def test_list_versions_http_denies_foreign_course(api_client):
    course_id = uuid4()
    _authorize_course(api_client, course_id)
    api_client["course_repo"].read_course_organization_id.return_value = uuid4()

    response = api_client["client"].get(f"/courses/{course_id}/versions")

    assert response.status_code == 403
    assert response.json()["error"]["code"]
    api_client["version_repo"].list_for_course.assert_not_awaited()


def test_teacher_and_student_course_list_http_keep_course_id_and_version_metadata(api_client):

    course_id, working_id, published_id = uuid4(), uuid4(), uuid4()
    base = {
        "id": course_id,
        "created_at": __import__("datetime").datetime.now(__import__("datetime").UTC),
        "updated_at": __import__("datetime").datetime.now(__import__("datetime").UTC),
        "popularity": 0,
        "creator_id": api_client["identity"].id,
        "organization_id": api_client["identity"].organization_id,
        "visibility": "public",
        "enrollment_mode": "open",
        "published_version_id": published_id,
        "title": "working title",
        "description": "working description",
        "difficulty": "beginner",
        "tags": ["working"],
        "image_url": None,
        "learning_objectives": [],
        "version": 3,
        "version_id": working_id,
        "version_status": "draft",
        "published_version": 2,
    }
    page = Page(
        items=[base],
        meta=OffsetMeta(page=1, size=1, total=1, pages=1, has_next=False, has_prev=False),
    )
    api_client["course_repo"].find_user_courses.return_value = page
    response = api_client["client"].post(
        "/courses/my-courses", json={"type": "offset", "page": 1, "size": 1}
    )
    assert response.status_code == 200, response.text
    item = response.json()["items"][0]
    assert item["id"] == str(course_id)
    assert item["versionId"] == str(working_id)
    assert item["version"] == 3
    assert item["publishedVersion"] == 2
    assert item["publishedVersionId"] == str(published_id)
    assert item["imageUrl"] is None

    no_version = {
        **base,
        "published_version_id": None,
        "title": None,
        "description": None,
        "difficulty": None,
        "tags": [],
        "learning_objectives": [],
        "version": None,
        "version_id": None,
        "version_status": None,
        "published_version": None,
    }
    api_client["course_repo"].find_user_courses.return_value = Page(
        items=[no_version],
        meta=OffsetMeta(page=1, size=1, total=1, pages=1, has_next=False, has_prev=False),
    )
    response = api_client["client"].post(
        "/courses/my-courses", json={"type": "offset", "page": 1, "size": 1}
    )
    assert response.status_code == 200, response.text
    assert response.json()["items"][0]["title"] is None
    assert response.json()["items"][0]["tags"] == []
    assert response.json()["items"][0]["learningObjectives"] == []

    student_item = {
        **base,
        "title": "v1 title",
        "description": "v1 description",
        "tags": ["v1"],
        "version": 1,
        "version_id": uuid4(),
        "version_status": "archived",
        "published_version_id": published_id,
        "published_version": 2,
    }
    student_page = Page(
        items=[student_item],
        meta=OffsetMeta(page=1, size=1, total=1, pages=1, has_next=False, has_prev=False),
    )
    api_client["course_repo"].find_member_courses.return_value = student_page
    response = api_client["client"].get("/members", params={"page": 1, "size": 1})
    assert response.status_code == 200, response.text
    student = response.json()["items"][0]
    assert student["id"] == str(course_id)
    assert student["versionId"] == str(student_item["version_id"])
    assert student["version"] == 1
    assert student["versionStatus"] == "archived"
    assert student["publishedVersionId"] == str(published_id)
    assert student["publishedVersion"] == 2
    assert (
        api_client["course_repo"].find_user_courses.await_args.args[0] == api_client["identity"].id
    )
    assert (
        api_client["course_repo"].find_member_courses.await_args.args[0]
        == api_client["identity"].id
    )


def test_publish_http_transitions_draft_then_repeat(api_client):
    course_id, version_id = uuid4(), uuid4()
    version = _version(api_client, course_id, version_id)
    course = api_client["Course"](
        creator_id=api_client["identity"].id,
        organization_id=api_client["identity"].organization_id,
    )
    _authorize_course(api_client, course_id)
    api_client["course_repo"].lock_for_update.return_value = course
    api_client["version_repo"].lock_for_update.return_value = version
    api_client["version_repo"].publish_readiness.return_value = {
        "modules": 1,
        "lessons": 1,
        "empty_modules": 0,
        "draft_assignments": 0,
        "missing_practice": 0,
        "missing_tests": 0,
        "invalid_assignments": 0,
    }
    api_client["version_repo"].published.return_value = None

    first = api_client["client"].post(f"/courses/{course_id}/versions/{version_id}/publish")
    published_at = version.published_at
    retry = api_client["client"].post(f"/courses/{course_id}/versions/{version_id}/publish")

    assert first.status_code == retry.status_code == 200
    assert first.json()["id"] == retry.json()["id"] == str(version_id)
    assert first.json()["publishedAt"] == retry.json()["publishedAt"]
    assert version.status is api_client["CourseVersionStatus"].PUBLISHED
    assert version.published_at == published_at
    assert course.published_version_id == version_id
    api_client["version_repo"].publish_readiness.assert_awaited_once()
    api_client["session"].commit.assert_awaited_once()
    api_client["session"].rollback.assert_awaited_once()


def test_publish_http_response_failure_after_commit_can_be_retried(api_client, monkeypatch):
    course_id, version_id = uuid4(), uuid4()
    version = _version(api_client, course_id, version_id)
    course = api_client["Course"](
        creator_id=api_client["identity"].id,
        organization_id=api_client["identity"].organization_id,
    )
    _authorize_course(api_client, course_id)
    api_client["course_repo"].lock_for_update.return_value = course
    api_client["version_repo"].lock_for_update.return_value = version
    api_client["version_repo"].publish_readiness.return_value = {
        "modules": 1,
        "lessons": 1,
        "empty_modules": 0,
        "draft_assignments": 0,
        "missing_practice": 0,
        "missing_tests": 0,
        "invalid_assignments": 0,
    }
    api_client["version_repo"].published.return_value = None
    endpoint = next(
        route.endpoint
        for route in _HARNESS[2].routes
        if getattr(route, "name", None) == "publish_course_version"
    )
    response_builder = endpoint.__globals__["_response"]
    should_fail = True

    def fail_once(value):
        nonlocal should_fail
        if should_fail:
            should_fail = False
            raise RuntimeError("response construction failed after commit")
        return response_builder(value)

    monkeypatch.setitem(endpoint.__globals__, "_response", fail_once)
    url = f"/courses/{course_id}/versions/{version_id}/publish"
    with pytest.raises(RuntimeError, match="response construction failed after commit"):
        api_client["client"].post(url)

    assert api_client["session"].commit.await_count == 1
    assert version.status is api_client["CourseVersionStatus"].PUBLISHED
    assert course.published_version_id == version_id

    retry = api_client["client"].post(url)

    assert retry.status_code == 200
    assert retry.json()["id"] == str(version_id)
    assert (
        retry.json()["publishedAt"]
        == response_builder(version).model_dump(mode="json", by_alias=True)["publishedAt"]
    )
    assert api_client["session"].commit.await_count == 1
    api_client["session"].rollback.assert_awaited_once()


def test_delete_draft_http_returns_204_and_calls_guarded_service(api_client):
    course_id, version_id = uuid4(), uuid4()
    _authorize_course(api_client, course_id)
    api_client["course_repo"].lock_for_update.return_value = api_client["Course"](
        creator_id=api_client["identity"].id,
        organization_id=api_client["identity"].organization_id,
    )
    api_client["version_repo"].active_count.return_value = 3
    api_client["version_repo"].lock_for_update.return_value = _version(
        api_client, course_id, version_id
    )

    response = api_client["client"].delete(f"/courses/{course_id}/versions/{version_id}")

    assert response.status_code == 204
    api_client["version_repo"].delete_draft.assert_awaited_once_with(version_id)
    api_client["session"].commit.assert_awaited_once()


def test_lesson_progress_create_http_checks_exact_module_parent(api_client, monkeypatch):
    from types import SimpleNamespace

    course_id, version_id = uuid4(), uuid4()
    module_a, module_b, module_other_version = uuid4(), uuid4(), uuid4()
    lesson_a, lesson_b = uuid4(), uuid4()
    user_id = uuid4()
    member = SimpleNamespace(
        id=uuid4(),
        user_id=user_id,
        course_id=course_id,
        role=api_client["MemberRole"].MEMBER,
        course_version_id=version_id,
    )
    api_client["identity_holder"]["value"] = api_client["Identity"](
        id=user_id,
        type=api_client["IdentityType"].USER,
        organization_id=api_client["identity"].organization_id,
        permissions=frozenset({COURSE_READ_PERMISSION.code}),
        roles=frozenset(),
    )
    api_client["member_repo"].read_active_student_for_course.return_value = member
    api_client["member_repo"].read_role.return_value = api_client["MemberRole"].MEMBER
    api_client["lesson_repo"].read_course_ownership.side_effect = lambda lesson_id: (
        course_id,
        api_client["identity"].id,
        version_id,
    )
    api_client["lesson_repo"].read_course_organization_id.return_value = api_client[
        "identity"
    ].organization_id
    api_client["lesson_repo"].read_active_for_update.side_effect = lambda lesson_id: (
        SimpleNamespace(module_id=module_a if lesson_id == lesson_a else module_b)
    )
    api_client["course_repo"].read_course_settings_for_version.return_value = SimpleNamespace(
        navigation_policy="free"
    )
    api_client["course_repo"].get_by_member.return_value = SimpleNamespace(id=uuid4())
    api_client["course_repo"].exist_by_member.return_value = False
    monkeypatch.setitem(
        LESSON_PROGRESS_CREATE.__globals__,
        "map_to_response",
        lambda progress: SimpleNamespace(
            id=uuid4(),
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
            module_progress_id=progress.module_progress_id,
            lesson_id=progress.lesson_id,
        ),
    )

    matching = api_client["client"].post(f"/progress/module/{module_a}/lessons/{lesson_a}")
    assert matching.status_code == 201, matching.text
    api_client["course_repo"].create.assert_awaited_once()
    api_client["session"].commit.assert_awaited_once()

    api_client["course_repo"].create.reset_mock()
    api_client["session"].commit.reset_mock()
    same_version_mismatch = api_client["client"].post(
        f"/progress/module/{module_b}/lessons/{lesson_a}"
    )
    assert same_version_mismatch.status_code == 404
    api_client["course_repo"].create.assert_not_awaited()
    api_client["session"].commit.assert_not_awaited()

    other_version_mismatch = api_client["client"].post(
        f"/progress/module/{module_other_version}/lessons/{lesson_a}"
    )
    assert other_version_mismatch.status_code == 404
    api_client["course_repo"].create.assert_not_awaited()
    api_client["session"].commit.assert_not_awaited()


def test_theory_session_history_http_checks_member_version_and_preserves_teacher_access(
    api_client,
):
    member_role = api_client["MemberRole"]
    read_permission_code = THEORY_READ_PERMISSION.code
    course_id, version_id, lesson_id, member_id = (uuid4() for _ in range(4))
    identity = api_client["identity"]
    api_client["identity_holder"]["value"] = api_client["Identity"](
        id=identity.id,
        type=identity.type,
        organization_id=identity.organization_id,
        permissions=frozenset({read_permission_code}),
        roles=frozenset(),
    )
    api_client["lesson_repo"].read_course_ownership.return_value = (
        course_id,
        uuid4(),
        version_id,
    )
    api_client["lesson_repo"].read_course_organization_id.return_value = identity.organization_id
    api_client["member_repo"].read_role.return_value = member_role.TEACHER
    api_client["member_repo"].read_active_student_for_course.return_value = None
    api_client["member_repo"].read_active_member_for_course.return_value = SimpleNamespace(
        id=member_id,
        user_id=uuid4(),
        course_id=course_id,
        role=member_role.MEMBER,
        course_version_id=version_id,
    )
    api_client["course_repo"].find.return_value = []
    api_client["member_repo"].read_role.return_value = member_role.MEMBER
    api_client["member_repo"].read_active_student_for_course.return_value = SimpleNamespace(
        id=uuid4(),
        course_version_id=version_id,
    )
    student_denied = api_client["client"].get(f"/theory-sessions/{lesson_id}/members/{member_id}")
    assert student_denied.status_code == 403
    api_client["course_repo"].find.assert_not_awaited()
    api_client["session"].commit.assert_not_awaited()

    api_client["member_repo"].read_active_student_for_course.return_value = None
    api_client["member_repo"].read_role.return_value = None
    unbound_denied = api_client["client"].get(f"/theory-sessions/{lesson_id}/members/{member_id}")
    assert unbound_denied.status_code == 403
    api_client["course_repo"].find.assert_not_awaited()
    api_client["session"].commit.assert_not_awaited()

    api_client["member_repo"].read_active_student_for_course.return_value = None
    api_client["member_repo"].read_role.return_value = member_role.TEACHER
    api_client["identity_holder"]["value"] = api_client["Identity"](
        id=identity.id,
        type=identity.type,
        organization_id=identity.organization_id,
        permissions=frozenset(),
        roles=frozenset(),
    )
    no_permission = api_client["client"].get(f"/theory-sessions/{lesson_id}/members/{member_id}")
    assert no_permission.status_code == 403
    api_client["course_repo"].find.assert_not_awaited()
    api_client["session"].commit.assert_not_awaited()

    api_client["identity_holder"]["value"] = api_client["Identity"](
        id=identity.id,
        type=identity.type,
        organization_id=identity.organization_id,
        permissions=frozenset({read_permission_code}),
        roles=frozenset(),
    )
    response = api_client["client"].get(f"/theory-sessions/{lesson_id}/members/{member_id}")

    assert response.status_code == 200, response.text
    api_client["course_repo"].find.assert_awaited_once()
    assert api_client["member_repo"].read_active_member_for_course.await_count == 4
    api_client["member_repo"].read_active_member_for_course.assert_awaited_with(
        member_id, course_id
    )

    api_client[
        "member_repo"
    ].read_active_member_for_course.return_value.course_version_id = uuid4()
    denied = api_client["client"].get(f"/theory-sessions/{lesson_id}/members/{member_id}")
    assert denied.status_code == 403
    api_client["course_repo"].find.assert_awaited_once()


def test_student_can_read_own_theory_session_history_http(api_client):
    member_role = api_client["MemberRole"]
    course_id, version_id, lesson_id, member_id = (uuid4() for _ in range(4))
    identity = api_client["identity"]
    api_client["identity_holder"]["value"] = api_client["Identity"](
        id=identity.id,
        type=identity.type,
        organization_id=identity.organization_id,
        permissions=frozenset({THEORY_READ_PERMISSION.code}),
        roles=frozenset(),
    )
    api_client["lesson_repo"].read_course_ownership.return_value = (
        course_id,
        uuid4(),
        version_id,
    )
    api_client["lesson_repo"].read_course_organization_id.return_value = identity.organization_id
    member = SimpleNamespace(
        id=member_id,
        user_id=identity.id,
        course_id=course_id,
        role=member_role.MEMBER,
        course_version_id=version_id,
    )
    api_client["member_repo"].read_active_member_for_course.return_value = member
    api_client["member_repo"].read_active_student_for_course.return_value = member
    api_client["course_repo"].find.return_value = []

    response = api_client["client"].get(f"/theory-sessions/{lesson_id}/members/{member_id}")

    assert response.status_code == 200, response.text
    api_client["course_repo"].find.assert_awaited_once()
    assert api_client["course_repo"].find.await_args.kwargs["lesson_id"] == lesson_id
    assert api_client["course_repo"].find.await_args.kwargs["member_id"] == member_id
    api_client["session"].commit.assert_not_awaited()


def test_lesson_theory_session_create_and_patch_check_member_and_version_http(api_client):
    from datetime import UTC, datetime

    MemberRole = api_client["MemberRole"]
    course_id, version_id, lesson_id, member_id = (uuid4() for _ in range(4))
    now = datetime.now(UTC)
    identity = api_client["identity"]
    api_client["identity_holder"]["value"] = api_client["Identity"](
        id=identity.id,
        type=identity.type,
        organization_id=identity.organization_id,
        permissions=frozenset({THEORY_READ_PERMISSION.code, COURSE_READ_PERMISSION.code}),
        roles=frozenset(),
    )
    api_client["lesson_repo"].read_course_ownership.return_value = (
        course_id,
        identity.id,
        version_id,
    )
    api_client["lesson_repo"].read_course_organization_id.return_value = identity.organization_id
    api_client["lesson_repo"].read_previous_lesson_id.return_value = None
    api_client["course_repo"].read_course_settings_for_version.return_value = SimpleNamespace(
        navigation_policy="free"
    )
    api_client["member_repo"].read_role.return_value = None
    api_client["member_repo"].read_active_student_for_course.return_value = SimpleNamespace(
        id=member_id,
        user_id=identity.id,
        course_id=course_id,
        role=MemberRole.MEMBER,
        course_version_id=version_id,
    )
    api_client["course_repo"].create.return_value = SimpleNamespace(
        id=uuid4(),
        created_at=now,
        updated_at=now,
        completed_at=None,
        active_time_seconds=0,
        max_scroll_depth_percent=0,
    )

    created = api_client["client"].post(f"/theory-sessions/{lesson_id}")
    assert created.status_code == 201, created.text
    api_client["course_repo"].create.assert_awaited_once()
    api_client["session"].commit.assert_awaited_once()

    theory_session_id = uuid4()
    stored_session = SimpleNamespace(
        id=theory_session_id,
        lesson_id=lesson_id,
        member_id=member_id,
        created_at=now,
        updated_at=now,
        completed_at=None,
        active_time_seconds=0,
        max_scroll_depth_percent=0,
        edit=Mock(),
    )
    api_client["course_repo"].read.return_value = stored_session
    patched = api_client["client"].patch(
        f"/theory-sessions/{theory_session_id}", json={"activeTimeSeconds": 12}
    )
    assert patched.status_code == 200, patched.text
    stored_session.edit.assert_called_once_with(active_time_seconds=12)
    api_client["course_repo"].update.assert_awaited_once_with(stored_session)

    stored_session.edit.reset_mock()
    api_client["course_repo"].update.reset_mock()
    commits_before_denial = api_client["session"].commit.await_count
    api_client["lesson_repo"].read_course_organization_id.return_value = uuid4()
    wrong_organization = api_client["client"].patch(
        f"/theory-sessions/{theory_session_id}", json={"activeTimeSeconds": 55}
    )
    assert wrong_organization.status_code == 403
    stored_session.edit.assert_not_called()
    api_client["course_repo"].update.assert_not_awaited()
    assert api_client["session"].commit.await_count == commits_before_denial

    api_client["lesson_repo"].read_course_organization_id.return_value = identity.organization_id
    stored_session.member_id = uuid4()
    api_client["course_repo"].update.reset_mock()
    denied = api_client["client"].patch(
        f"/theory-sessions/{theory_session_id}", json={"activeTimeSeconds": 99}
    )
    assert denied.status_code == 403
    api_client["course_repo"].update.assert_not_awaited()
