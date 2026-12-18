from importlib import import_module
from unittest.mock import AsyncMock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

_harness = import_module("tests.unit.courses.test_course_versioning_api")

from src.courses.application.catalog.dtos.basic import (  # noqa: E402
    LearningModuleDTO,
    LessonBasicInfoDTO,
    StudentLearningProgramDTO,
)
from src.courses.application.catalog.dtos.settings import (  # noqa: E402
    AssignmentSettingsDTO,
    CourseSettingsDTO,
)
from src.courses.domain.assessment.enums import AssignmentType  # noqa: E402
from src.courses.domain.catalog.enums import DifficultyLevel  # noqa: E402
from src.courses.domain.enrollment.entities import Member  # noqa: E402
from src.courses.domain.enrollment.vo import MemberRole  # noqa: E402
from src.courses.domain.permissions.courses import READ  # noqa: E402


def test_student_learning_http_uses_archived_binding_and_denies_other_versions():
    Identity, IdentityType = _harness._HARNESS[10], _harness._HARNESS[11]
    get_current_identity = _harness._HARNESS[12]
    setup_exception_handlers = _harness._HARNESS[13]
    user_id, org_id, course_id = uuid4(), uuid4(), uuid4()
    v1, v2, v3 = uuid4(), uuid4(), uuid4()
    module_v1, lesson_v1, lesson_v2, lesson_v3 = (uuid4() for _ in range(4))
    identity = Identity(
        id=user_id,
        type=IdentityType.USER,
        organization_id=org_id,
        permissions=frozenset({READ.code}),
        roles=frozenset(),
    )
    member = Member(
        id=uuid4(),
        user_id=user_id,
        course_id=course_id,
        role=MemberRole.STUDENT,
        course_version_id=v1,
    )
    course_repo, member_repo, lesson_repo, module_repo = (
        AsyncMock(),
        AsyncMock(),
        AsyncMock(),
        AsyncMock(),
    )
    course_repo.read_course_ownership.return_value = (course_id, uuid4(), v3)
    course_repo.read_course_organization_id.return_value = org_id
    course_repo.get_student_learning_program.return_value = StudentLearningProgramDTO(
        id=course_id,
        version_id=v1,
        title="Pinned v1",
        description="v1 description",
        difficulty=DifficultyLevel.BEGINNER,
        tags=["v1"],
        image_url="https://example.test/v1.png",
        version=1,
        learning_objectives=["v1 objective"],
        modules=[],
        course_settings=CourseSettingsDTO(),
        assignment_settings=AssignmentSettingsDTO(),
        assignment_types=[],
    )
    member_repo.read_role.return_value = MemberRole.STUDENT
    member_repo.read_active_student_for_course.return_value = member
    module_repo.select_learning_structure_by_version.return_value = [
        LearningModuleDTO(
            id=module_v1,
            title="v1 module",
            description="module v1",
            rank="a",
            learning_objectives=[],
            lessons=[
                LessonBasicInfoDTO(
                    id=lesson_v1,
                    title="v1 lesson",
                    description="lesson v1",
                    rank="a",
                    learning_objectives=[],
                    assignment_types=[],
                )
            ],
            assignment_types=[AssignmentType.PRACTICE],
        )
    ]
    lesson_repo.read_course_ownership.side_effect = lambda lesson_id: {
        lesson_v1: (course_id, uuid4(), v1),
        lesson_v2: (course_id, uuid4(), v2),
        lesson_v3: (course_id, uuid4(), v3),
    }.get(lesson_id)
    lesson_repo.read_course_organization_id.return_value = org_id
    lesson_repo.exists.return_value = True
    lesson_repo.get_content_blocks_by_id.side_effect = lambda lesson_id: [
        {"lesson": str(lesson_id)}
    ]

    app = FastAPI()
    setup_exception_handlers(app)
    app.include_router(_harness.LEARNING_V1_ROUTER, prefix="/api/v1")
    app.include_router(_harness.MATERIAL_ROUTERS[0], prefix="/api/v1")
    registered_paths = app.openapi()["paths"]
    assert "/api/v1/courses/{uid}/learning" in registered_paths
    assert "/api/v1/progress/courses/{uid}" in registered_paths
    assert "/api/v1/progress/courses/{uid}/learning" not in registered_paths
    app.dependency_overrides[_harness._repo_provider] = lambda: course_repo
    app.dependency_overrides[_harness._member_provider] = lambda: member_repo
    app.dependency_overrides[_harness._lesson_repo_provider] = lambda: lesson_repo
    app.dependency_overrides[_harness._module_repo_provider] = lambda: module_repo
    identity_holder = {"value": identity}
    app.dependency_overrides[get_current_identity] = lambda: identity_holder["value"]

    provider_values = {
        "_repo_provider": course_repo,
        "_member_provider": member_repo,
        "_lesson_repo_provider": lesson_repo,
        "_module_repo_provider": module_repo,
    }

    def override_providers(dependant):
        call = getattr(dependant, "call", None)
        name = getattr(call, "__name__", None)
        if name in provider_values:
            app.dependency_overrides[call] = lambda value=provider_values[name]: value
        for child in getattr(dependant, "dependencies", ()):
            override_providers(child)

    for route in (*_harness.LEARNING_V1_ROUTER.routes, *_harness.MATERIAL_ROUTERS[0].routes):
        dependant = getattr(route, "dependant", None)
        if dependant is not None:
            override_providers(dependant)

    with TestClient(app) as client:
        response = client.get(f"/api/v1/courses/{course_id}/learning")
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["version"] == 1
        assert body["versionId"] == str(v1)
        assert body["title"] == "Pinned v1"
        assert body["imageUrl"] == "https://example.test/v1.png"
        assert body["modules"][0]["lessons"][0]["id"] == str(lesson_v1)
        assert client.get(f"/api/v1/lessons/{lesson_v1}/theory").status_code == 200
        assert client.get(f"/api/v1/lessons/{lesson_v2}/theory").status_code == 403
        assert client.get(f"/api/v1/lessons/{lesson_v3}/theory").status_code == 403

        member_repo.read_active_student_for_course.return_value = None
        before_missing_member = course_repo.get_student_learning_program.await_count
        assert client.get(f"/api/v1/courses/{course_id}/learning").status_code == 404
        assert course_repo.get_student_learning_program.await_count == before_missing_member

        member_repo.read_active_student_for_course.return_value = member
        identity_holder["value"] = Identity(
            id=user_id,
            type=IdentityType.USER,
            organization_id=uuid4(),
            permissions=frozenset({READ.code}),
            roles=frozenset(),
        )
        assert client.get(f"/api/v1/courses/{course_id}/learning").status_code == 403
