import importlib
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from ddf.application.exceptions import NotFoundError
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.courses.application.catalog.dtos.basic import LessonBasicInfoDTO
from src.courses.domain.catalog.entities import Course, CourseVersion, Lesson, Module
from src.courses.domain.catalog.enums import CourseVersionStatus, DifficultyLevel
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.domain.permissions.courses import DELETE, READ

_harness = sys.modules.get("test_course_versioning_api") or importlib.import_module(
    "tests.unit.courses.test_course_versioning_api"
)
_HARNESS = _harness._HARNESS
MATERIAL_ROUTERS = _harness.MATERIAL_ROUTERS
_dispatcher_provider = _harness._dispatcher_provider
_lesson_repo_provider = _harness._lesson_repo_provider
_member_provider = _harness._member_provider
_module_repo_provider = _harness._module_repo_provider
_repo_provider = _harness._repo_provider
_session_provider = _harness._session_provider
_version_repo_provider = _harness._version_repo_provider


@pytest.fixture
def material_client():
    (
        _before,
        _course_router,
        _versions_router,
        _Course,
        _CourseVersion,
        _Status,
        _Difficulty,
        _MemberRole,
        _CREATE,
        UPDATE,
        Identity,
        IdentityType,
        get_current_identity,
        setup_exception_handlers,
    ) = _HARNESS
    lesson_router, module_router = MATERIAL_ROUTERS
    app = FastAPI()
    setup_exception_handlers(app)
    app.include_router(lesson_router)
    app.include_router(module_router)

    course_id, version_id, module_id, lesson_id = (uuid4() for _ in range(4))
    org_id, owner_id = uuid4(), uuid4()
    course_repo, version_repo, member_repo = AsyncMock(), AsyncMock(), AsyncMock()
    lesson_repo, module_repo, session, dispatcher = (
        AsyncMock(),
        AsyncMock(),
        AsyncMock(),
        AsyncMock(),
    )
    identity = Identity(
        id=owner_id,
        type=IdentityType.USER,
        organization_id=org_id,
        permissions=frozenset({UPDATE.code, DELETE.code}),
        roles=frozenset(),
    )
    course_repo.read_course_ownership.return_value = (course_id, owner_id, version_id)
    course_repo.read_course_organization_id.return_value = org_id
    member_repo.read_role.return_value = MemberRole.TEACHER
    course_repo.lock_for_update.return_value = Course(
        creator_id=owner_id,
        organization_id=org_id,
    )
    draft = CourseVersion(
        id=version_id,
        course_id=course_id,
        version=3,
        title="Draft",
        description="",
        difficulty=DifficultyLevel.BEGINNER,
        tags=[],
        status=CourseVersionStatus.DRAFT,
    )
    version_repo.lock_for_update.return_value = draft
    module = Module(
        id=module_id,
        course_version_id=version_id,
        title="Module",
        description="",
        rank="a",
    )
    lesson = Lesson(
        id=lesson_id,
        module_id=module_id,
        title="Lesson",
        description="",
        rank="a",
    )
    module_repo.read_course_ownership.return_value = (course_id, owner_id, version_id)
    module_repo.read_active_for_update.return_value = module
    module_repo.read.return_value = module
    lesson_repo.read_course_ownership.return_value = (course_id, owner_id, version_id)
    lesson_repo.read.return_value = lesson
    lesson_repo.read_active_for_update.return_value = lesson
    lesson_repo.find_rank_bounds.return_value = (None, None)

    app.dependency_overrides[_repo_provider] = lambda: course_repo
    app.dependency_overrides[_version_repo_provider] = lambda: version_repo
    app.dependency_overrides[_member_provider] = lambda: member_repo
    app.dependency_overrides[_module_repo_provider] = lambda: module_repo
    app.dependency_overrides[_lesson_repo_provider] = lambda: lesson_repo
    app.dependency_overrides[_session_provider] = lambda: session
    app.dependency_overrides[_dispatcher_provider] = lambda: dispatcher
    identity_holder = {"value": identity}
    app.dependency_overrides[get_current_identity] = lambda: identity_holder["value"]
    client = TestClient(app)
    try:
        yield {
            "client": client,
            "course_id": course_id,
            "version_id": version_id,
            "module_id": module_id,
            "lesson_id": lesson_id,
            "course_repo": course_repo,
            "version_repo": version_repo,
            "member_repo": member_repo,
            "module_repo": module_repo,
            "lesson_repo": lesson_repo,
            "session": session,
            "dispatcher": dispatcher,
            "identity": identity,
            "identity_holder": identity_holder,
            "org_id": org_id,
            "owner_id": owner_id,
            "Identity": Identity,
            "IdentityType": IdentityType,
            "UPDATE": UPDATE,
            "READ": READ,
        }
    finally:
        client.close()


def _authorize_material(context, repo, *, course_id=None, owner_id=None, organization_id=None):
    repo.read_course_ownership.return_value = (
        course_id or context["course_id"],
        owner_id or context["owner_id"],
        context["version_id"],
    )
    repo.read_course_organization_id.return_value = organization_id or context["org_id"]
    context["member_repo"].read_role.return_value = MemberRole.TEACHER


def test_student_module_http_rejects_another_pinned_version(material_client):
    c = material_client
    identity = c["Identity"](
        id=c["owner_id"],
        type=c["IdentityType"].USER,
        organization_id=c["org_id"],
        permissions=frozenset({READ.code}),
        roles=frozenset(),
    )
    c["identity_holder"]["value"] = identity
    c["member_repo"].read_role.return_value = MemberRole.STUDENT
    c["member_repo"].read_active_student_for_course.return_value = SimpleNamespace(
        id=uuid4(),
        user_id=c["owner_id"],
        course_id=c["course_id"],
        role=MemberRole.STUDENT,
        course_version_id=uuid4(),
    )

    response = c["client"].get(f"/modules/{c['module_id']}")

    assert response.status_code == 403
    c["module_repo"].get_by_id_basic_info.assert_not_awaited()


def test_legacy_create_lesson_http_checks_real_access_and_uses_draft_coordinator(material_client):
    c = material_client
    _authorize_material(c, c["module_repo"])
    response = c["client"].post(
        f"/lessons/{c['module_id']}",
        json={"title": "New", "description": "", "learningObjectives": ["goal"]},
    )

    assert response.status_code == 201
    assert response.json()["moduleId"] == str(c["module_id"])
    c["lesson_repo"].create.assert_awaited_once()
    c["dispatcher"].assert_awaited_once()
    c["session"].commit.assert_not_awaited()


@pytest.mark.parametrize(
    "status",
    [
        CourseVersionStatus.PUBLISHED,
        CourseVersionStatus.ARCHIVED,
        CourseVersionStatus.IN_GENERATION,
    ],
)
def test_legacy_patch_theory_http_rejects_non_draft_without_write(material_client, status):
    c = material_client
    _authorize_material(c, c["lesson_repo"])
    c["version_repo"].lock_for_update.return_value.status = status
    response = c["client"].patch(
        f"/lessons/{c['lesson_id']}",
        json={"contentBlocks": [{"content_type": "text", "md_content": "changed"}]},
    )

    assert response.status_code == 409
    c["lesson_repo"].update.assert_not_awaited()
    c["dispatcher"].assert_not_awaited()
    c["session"].commit.assert_not_awaited()


def test_legacy_delete_lesson_http_blocks_assignment_dependency(material_client):
    c = material_client
    _authorize_material(c, c["lesson_repo"])
    c["lesson_repo"].has_delete_dependencies.return_value = True
    response = c["client"].delete(f"/lessons/{c['lesson_id']}")

    assert response.status_code == 409
    c["lesson_repo"].delete.assert_not_awaited()
    c["dispatcher"].assert_not_awaited()
    c["session"].commit.assert_not_awaited()


def test_copy_lesson_http_duplicates_inside_draft_and_commits(material_client):
    c = material_client
    _authorize_material(c, c["course_repo"])
    c["lesson_repo"].read_course_ownership.return_value = (
        c["course_id"],
        c["owner_id"],
        c["version_id"],
    )
    c["module_repo"].read_course_ownership.return_value = (
        c["course_id"],
        c["owner_id"],
        c["version_id"],
    )
    c["version_repo"].read_for_course.return_value = c["version_repo"].lock_for_update.return_value
    copied_lesson = Lesson(
        id=uuid4(),
        module_id=c["module_id"],
        title="Lesson copy",
        description="",
        rank="b",
    )
    c["lesson_repo"].copy_to_draft.return_value = copied_lesson
    response = c["client"].post(
        f"/courses/{c['course_id']}/versions/{c['version_id']}/lessons/copy",
        json={
            "sourceLessonId": str(c["lesson_id"]),
            "targetModuleId": str(c["module_id"]),
            "copyContent": False,
            "copyAssignments": True,
            "position": {},
        },
    )

    assert response.status_code == 201
    assert response.json()["id"] == str(copied_lesson.id)
    assert copied_lesson.id != c["lesson_id"]
    c["lesson_repo"].copy_to_draft.assert_awaited_once()
    assert c["lesson_repo"].copy_to_draft.await_args.kwargs["copy_content"] is False
    assert c["lesson_repo"].copy_to_draft.await_args.kwargs["copy_assignments"] is True
    c["session"].commit.assert_awaited_once()


def test_copy_module_http_copies_to_target_draft_and_returns_new_id(material_client):
    c = material_client
    _authorize_material(c, c["course_repo"])
    c["module_repo"].read_course_ownership.return_value = (
        c["course_id"],
        c["owner_id"],
        c["version_id"],
    )
    c["version_repo"].read_for_course.return_value = c["version_repo"].lock_for_update.return_value
    copied_module = Module(
        id=uuid4(),
        course_version_id=c["version_id"],
        title="Module copy",
        description="",
        rank="b",
    )
    c["module_repo"].copy_to_draft.return_value = copied_module
    response = c["client"].post(
        f"/courses/{c['course_id']}/versions/{c['version_id']}/modules/copy",
        json={
            "sourceModuleId": str(c["module_id"]),
            "copyLessons": True,
            "copyContent": False,
            "copyAssignments": True,
            "position": {},
        },
    )

    assert response.status_code == 201
    assert response.json()["id"] == str(copied_module.id)
    assert copied_module.id != c["module_id"]
    c["module_repo"].copy_to_draft.assert_awaited_once()
    assert c["module_repo"].copy_to_draft.await_args.kwargs["copy_content"] is False
    assert c["session"].commit.await_count == 1


def test_copy_module_http_rejects_source_from_another_course(material_client):
    c = material_client
    _authorize_material(c, c["course_repo"])
    c["module_repo"].read_course_ownership.return_value = (uuid4(), c["owner_id"], c["version_id"])
    response = c["client"].post(
        f"/courses/{c['course_id']}/versions/{c['version_id']}/modules/copy",
        json={"sourceModuleId": str(c["module_id"])},
    )

    assert response.status_code == 404
    c["module_repo"].copy_to_draft.assert_not_awaited()
    c["session"].commit.assert_not_awaited()


def test_copy_module_rejects_content_without_lessons_before_repository_write(material_client):
    c = material_client
    _authorize_material(c, c["course_repo"])
    c["module_repo"].read_course_ownership.return_value = (
        c["course_id"],
        c["owner_id"],
        c["version_id"],
    )
    c["version_repo"].read_for_course.return_value = c["version_repo"].lock_for_update.return_value
    response = c["client"].post(
        f"/courses/{c['course_id']}/versions/{c['version_id']}/modules/copy",
        json={
            "sourceModuleId": str(c["module_id"]),
            "copyLessons": False,
            "copyContent": True,
        },
    )

    assert response.status_code == 400
    c["module_repo"].copy_to_draft.assert_not_awaited()
    c["session"].commit.assert_not_awaited()
    c["session"].rollback.assert_awaited_once()


def test_copy_lesson_http_rejects_non_draft_target_without_write(material_client):
    c = material_client
    _authorize_material(c, c["course_repo"])
    c["lesson_repo"].read_course_ownership.return_value = (
        c["course_id"],
        c["owner_id"],
        c["version_id"],
    )
    c["module_repo"].read_course_ownership.return_value = (
        c["course_id"],
        c["owner_id"],
        c["version_id"],
    )
    c["version_repo"].lock_for_update.return_value.status = CourseVersionStatus.ARCHIVED
    response = c["client"].post(
        f"/courses/{c['course_id']}/versions/{c['version_id']}/lessons/copy",
        json={"sourceLessonId": str(c["lesson_id"]), "targetModuleId": str(c["module_id"])},
    )

    assert response.status_code == 409
    c["lesson_repo"].copy_to_draft.assert_not_awaited()
    c["session"].commit.assert_not_awaited()


def test_copy_lesson_http_rejects_foreign_source_without_write(material_client):
    c = material_client
    _authorize_material(c, c["course_repo"])
    c["lesson_repo"].read_course_ownership.return_value = (uuid4(), c["owner_id"], c["version_id"])
    response = c["client"].post(
        f"/courses/{c['course_id']}/versions/{c['version_id']}/lessons/copy",
        json={"sourceLessonId": str(c["lesson_id"]), "targetModuleId": str(c["module_id"])},
    )

    assert response.status_code == 404
    c["lesson_repo"].copy_to_draft.assert_not_awaited()
    c["session"].commit.assert_not_awaited()


def test_module_create_http_validates_course_version_and_returns_parent_id(material_client):
    c = material_client
    _authorize_material(c, c["course_repo"])
    c["module_repo"].find_rank_bounds.return_value = (None, None)
    response = c["client"].post(
        f"/courses/{c['course_id']}/versions/{c['version_id']}/modules",
        json={"title": "New module", "description": "", "learningObjectives": ["goal"]},
    )

    assert response.status_code == 201
    assert response.json()["courseVersionId"] == str(c["version_id"])
    c["module_repo"].create.assert_awaited_once()
    c["session"].commit.assert_awaited_once()


def test_module_patch_http_rejects_non_draft_without_write(material_client):
    c = material_client
    _authorize_material(c, c["course_repo"])
    c["module_repo"].read_course_ownership.return_value = (
        c["course_id"],
        c["owner_id"],
        c["version_id"],
    )
    c["module_repo"].read_active_for_update.return_value = Module(
        id=c["module_id"],
        course_version_id=c["version_id"],
        title="Old",
        description="",
        rank="a",
    )
    c["version_repo"].lock_for_update.return_value.status = CourseVersionStatus.ARCHIVED
    response = c["client"].patch(
        f"/courses/{c['course_id']}/versions/{c['version_id']}/modules/{c['module_id']}",
        json={"title": "Changed"},
    )

    assert response.status_code == 409
    c["module_repo"].update.assert_not_awaited()
    c["session"].commit.assert_not_awaited()


def test_module_delete_http_checks_all_dependency_results(material_client):
    c = material_client
    _authorize_material(c, c["course_repo"])
    c["module_repo"].read_course_ownership.return_value = (
        c["course_id"],
        c["owner_id"],
        c["version_id"],
    )
    c["module_repo"].read_active_for_update.return_value = Module(
        id=c["module_id"],
        course_version_id=c["version_id"],
        title="Module",
        description="",
        rank="a",
    )
    c["module_repo"].has_delete_dependencies.return_value = True
    response = c["client"].delete(
        f"/courses/{c['course_id']}/versions/{c['version_id']}/modules/{c['module_id']}"
    )

    assert response.status_code == 409
    c["module_repo"].delete.assert_not_awaited()
    c["session"].commit.assert_not_awaited()


@pytest.mark.parametrize("denial", ["foreign_org", "student", "missing_permission"])
def test_legacy_lesson_create_http_denies_unauthorized_manager_without_write(
    material_client, denial
):
    c = material_client
    _authorize_material(c, c["module_repo"])
    if denial == "foreign_org":
        c["module_repo"].read_course_organization_id.return_value = uuid4()
    elif denial == "student":
        c["module_repo"].read_course_ownership.return_value = (
            c["course_id"],
            uuid4(),
            c["version_id"],
        )
        c["member_repo"].read_role.return_value = MemberRole.STUDENT
    else:
        c["identity_holder"]["value"] = c["Identity"](
            id=c["owner_id"],
            type=c["IdentityType"].USER,
            organization_id=c["org_id"],
            permissions=frozenset(),
            roles=frozenset(),
        )
    response = c["client"].post(
        f"/lessons/{c['module_id']}",
        json={"title": "New", "description": "", "learningObjectives": []},
    )

    assert response.status_code == 403
    c["lesson_repo"].create.assert_not_awaited()
    c["course_repo"].lock_for_update.assert_not_awaited()
    c["dispatcher"].assert_not_awaited()


def test_legacy_move_lesson_http_rejects_cross_version_target_without_write(material_client):
    c = material_client
    _authorize_material(c, c["lesson_repo"])
    target_id = uuid4()
    c["module_repo"].read_course_ownership.return_value = (c["course_id"], c["owner_id"], uuid4())
    response = c["client"].patch(
        f"/lessons/{c['lesson_id']}/move",
        json={"moduleId": str(target_id)},
    )
    assert response.status_code == 409
    c["lesson_repo"].update.assert_not_awaited()
    c["dispatcher"].assert_not_awaited()
    c["session"].rollback.assert_awaited_once()


def test_legacy_move_lesson_http_moves_within_draft(material_client):
    c = material_client
    _authorize_material(c, c["lesson_repo"])
    response = c["client"].patch(
        f"/lessons/{c['lesson_id']}/move",
        json={"moduleId": str(c["module_id"]), "position": {}},
    )
    assert response.status_code == 200
    assert response.json()["moduleId"] == str(c["module_id"])
    c["lesson_repo"].update.assert_awaited_once()
    c["dispatcher"].assert_awaited_once()


@pytest.mark.parametrize(
    "position",
    [
        {"beforeId": str(uuid4())},
        {"afterId": str(uuid4())},
        {},
    ],
)
def test_legacy_move_lesson_http_accepts_relative_positions(material_client, position):
    c = material_client
    _authorize_material(c, c["lesson_repo"])
    response = c["client"].patch(
        f"/lessons/{c['lesson_id']}/move",
        json={"moduleId": str(c["module_id"]), "position": position},
    )
    assert response.status_code == 200
    assert response.json()["id"] == str(c["lesson_id"])
    assert response.json()["moduleId"] == str(c["module_id"])
    c["lesson_repo"].update.assert_awaited_once()


def test_legacy_move_lesson_http_allows_empty_target_module(material_client):
    c = material_client
    _authorize_material(c, c["lesson_repo"])
    target_id = uuid4()
    target = Module(
        id=target_id, course_version_id=c["version_id"], title="Empty", description="", rank="b"
    )
    c["module_repo"].read_course_ownership.return_value = (
        c["course_id"],
        c["owner_id"],
        c["version_id"],
    )
    c["module_repo"].read_active_for_update.return_value = target
    c["lesson_repo"].find_rank_bounds.return_value = (None, None)
    response = c["client"].patch(
        f"/lessons/{c['lesson_id']}/move",
        json={"moduleId": str(target_id)},
    )
    assert response.status_code == 200
    assert response.json()["moduleId"] == str(target_id)
    c["lesson_repo"].find_rank_bounds.assert_awaited_once_with(
        module_id=target_id, before_id=None, after_id=None, exclude_id=c["lesson_id"]
    )


@pytest.mark.parametrize(
    "status",
    [
        CourseVersionStatus.PUBLISHED,
        CourseVersionStatus.ARCHIVED,
        CourseVersionStatus.IN_GENERATION,
    ],
)
def test_legacy_move_lesson_http_rejects_non_draft_without_write(material_client, status):
    c = material_client
    _authorize_material(c, c["lesson_repo"])
    c["version_repo"].lock_for_update.return_value.status = status
    response = c["client"].patch(
        f"/lessons/{c['lesson_id']}/move",
        json={"moduleId": str(c["module_id"])},
    )
    assert response.status_code == 409
    c["lesson_repo"].update.assert_not_awaited()
    c["dispatcher"].assert_not_awaited()
    c["session"].rollback.assert_awaited_once()


@pytest.mark.parametrize("anchor_kind", ["foreign", "deleted"])
def test_legacy_move_lesson_http_rejects_unavailable_anchor(material_client, anchor_kind):
    c = material_client
    _authorize_material(c, c["lesson_repo"])
    anchor_id = uuid4()
    c["lesson_repo"].find_rank_bounds.side_effect = NotFoundError("anchor not found")
    response = c["client"].patch(
        f"/lessons/{c['lesson_id']}/move",
        json={"moduleId": str(c["module_id"]), "position": {"beforeId": str(anchor_id)}},
    )
    assert response.status_code == 404
    c["lesson_repo"].update.assert_not_awaited()
    c["session"].rollback.assert_awaited_once()


def test_legacy_move_lesson_http_rejects_both_position_anchors(material_client):
    c = material_client
    _authorize_material(c, c["lesson_repo"])
    response = c["client"].patch(
        f"/lessons/{c['lesson_id']}/move",
        json={
            "moduleId": str(c["module_id"]),
            "position": {"beforeId": str(uuid4()), "afterId": str(uuid4())},
        },
    )
    assert response.status_code == 422
    c["lesson_repo"].update.assert_not_awaited()


def test_legacy_move_lesson_http_rejects_self_anchor_and_rolls_back(material_client):
    c = material_client
    _authorize_material(c, c["lesson_repo"])
    c["lesson_repo"].find_rank_bounds.side_effect = ValueError(
        "A lesson cannot be positioned relative to itself."
    )
    response = c["client"].patch(
        f"/lessons/{c['lesson_id']}/move",
        json={"moduleId": str(c["module_id"]), "position": {"beforeId": str(c["lesson_id"])}},
    )
    assert response.status_code == 400
    c["lesson_repo"].update.assert_not_awaited()
    c["session"].rollback.assert_awaited_once()


def test_module_move_http_succeeds_in_draft(material_client):
    c = material_client
    _authorize_material(c, c["course_repo"])
    c["module_repo"].find_rank_bounds.return_value = (None, None)
    response = c["client"].patch(
        f"/courses/{c['course_id']}/versions/{c['version_id']}/modules/{c['module_id']}/move",
        json={"position": {}},
    )
    assert response.status_code == 200
    c["module_repo"].lock_module.assert_awaited_once_with(c["module_id"])
    c["module_repo"].update.assert_awaited_once()
    c["session"].commit.assert_awaited_once()


def test_module_move_http_rejects_foreign_module(material_client):
    c = material_client
    _authorize_material(c, c["course_repo"])
    c["module_repo"].read_course_ownership.return_value = (uuid4(), c["owner_id"], uuid4())
    response = c["client"].patch(
        f"/courses/{c['course_id']}/versions/{c['version_id']}/modules/{c['module_id']}/move",
        json={"position": {}},
    )
    assert response.status_code == 404
    c["module_repo"].update.assert_not_awaited()
    c["session"].commit.assert_not_awaited()


def test_module_patch_http_rejects_unrelated_course_version_pair(material_client):
    c = material_client
    _authorize_material(c, c["course_repo"])
    c["version_repo"].lock_for_update.return_value = None
    response = c["client"].patch(
        f"/courses/{c['course_id']}/versions/{c['version_id']}/modules/{c['module_id']}",
        json={"title": "Changed"},
    )

    assert response.status_code == 409
    c["module_repo"].update.assert_not_awaited()
    c["session"].commit.assert_not_awaited()


def test_course_owner_without_member_can_read_draft_lesson_and_theory(material_client):
    c = material_client
    identity = c["identity"]
    c["identity_holder"]["value"] = c["Identity"](
        id=c["owner_id"],
        type=c["IdentityType"].USER,
        organization_id=c["org_id"],
        permissions=frozenset({READ.code}),
        roles=frozenset(),
    )
    c["lesson_repo"].read_course_ownership.return_value = (
        c["course_id"],
        c["owner_id"],
        c["version_id"],
    )
    c["lesson_repo"].read_course_organization_id.return_value = c["org_id"]
    c["member_repo"].read_role.return_value = None
    c["member_repo"].read_active_student_for_course.return_value = None
    c["lesson_repo"].get_by_id_basic_info.return_value = LessonBasicInfoDTO(
        id=c["lesson_id"],
        title="Draft lesson",
        description="",
        rank="a",
        assignment_types=[],
    )
    c["lesson_repo"].exists.return_value = True
    c["lesson_repo"].get_content_blocks_by_id.return_value = [{"type": "text"}]

    basic = c["client"].get(f"/lessons/{c['lesson_id']}")
    theory = c["client"].get(f"/lessons/{c['lesson_id']}/theory")

    assert basic.status_code == 200, basic.text
    assert theory.status_code == 200, theory.text
    c["member_repo"].read_active_student_for_course.assert_not_awaited()
    c["lesson_repo"].get_content_blocks_by_id.assert_awaited_once_with(c["lesson_id"])


def test_course_owner_from_foreign_organization_cannot_read_draft_lesson(material_client):
    c = material_client
    c["identity_holder"]["value"] = c["Identity"](
        id=c["owner_id"],
        type=c["IdentityType"].USER,
        organization_id=uuid4(),
        permissions=frozenset({READ.code}),
        roles=frozenset(),
    )
    c["lesson_repo"].read_course_ownership.return_value = (
        c["course_id"],
        c["owner_id"],
        c["version_id"],
    )
    c["lesson_repo"].read_course_organization_id.return_value = c["org_id"]
    c["member_repo"].read_role.return_value = None

    response = c["client"].get(f"/lessons/{c['lesson_id']}/theory")

    assert response.status_code == 403
    c["lesson_repo"].get_content_blocks_by_id.assert_not_awaited()


@pytest.mark.parametrize("access_case", ["deleted", "foreign_version"])
def test_direct_lesson_api_rejects_deleted_or_foreign_version(access_case, material_client):
    READ = next(
        route.endpoint.__globals__["READ"]
        for route in MATERIAL_ROUTERS[0].routes
        if "READ" in route.endpoint.__globals__
    )

    c = material_client
    identity = c["identity"]
    c["identity_holder"]["value"] = c["Identity"](
        id=identity.id,
        type=c["IdentityType"].USER,
        organization_id=identity.organization_id,
        permissions=frozenset({READ.code, c["UPDATE"].code}),
        roles=frozenset(),
    )
    if access_case == "deleted":
        c["lesson_repo"].read_course_ownership.return_value = None
    else:
        c["identity_holder"]["value"] = c["Identity"](
            id=uuid4(),
            type=c["IdentityType"].USER,
            organization_id=c["org_id"],
            permissions=frozenset({READ.code, c["UPDATE"].code}),
            roles=frozenset(),
        )
        _authorize_material(c, c["lesson_repo"])
        c["lesson_repo"].read_course_ownership.return_value = (
            c["course_id"],
            c["owner_id"],
            uuid4(),
        )
        c["member_repo"].read_role.return_value = MemberRole.STUDENT
        c["member_repo"].read_active_student_for_course.return_value = SimpleNamespace(
            course_version_id=c["version_id"],
            role=MemberRole.STUDENT,
            id=uuid4(),
        )

    response = c["client"].get(f"/lessons/{c['lesson_id']}/theory")

    assert response.status_code == (404 if access_case == "deleted" else 403)
    c["lesson_repo"].get_content_blocks_by_id.assert_not_awaited()
