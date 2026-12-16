"""Single-chain HTTP + PostgreSQL acceptance for course versioning.

No application lifespan is run. Only request identity and external event delivery are
adapted; route access dependencies, policies, services and SQL repositories are real.
"""

from typing import Annotated, Any

import asyncio
import os
import sys
from pathlib import Path
from types import ModuleType
from uuid import UUID, uuid4

import httpx
import pytest
from ddf.infra.database.sqlalchemy.base import Base
from fastapi import Depends, FastAPI
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Import mapped classes during collection, then restore these exact module objects after the
# course integration conftest isolates the src namespace at collection finish.
from src.courses.infra.assessment.database import models as _assessment_models
from src.courses.infra.catalog.database import models as _catalog_models
from src.courses.infra.enrollment.database import models as _enrollment_models
from src.courses.infra.learning.database import models as _learning_models

_MODEL_MODULES = {
    name: module
    for name, module in sys.modules.items()
    if name.startswith("src.courses.infra.") and name.endswith(".models")
}
DATABASE_URL = os.environ.get("COURSE_VERSIONING_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set COURSE_VERSIONING_TEST_DATABASE_URL to the explicitly isolated PostgreSQL target",
)
APPROVED = ("postgresql+asyncpg", "localhost", 5433, "course_versioning_test", "user")
TIMEOUT = 15
_SOURCE_ROOT = Path(__file__).resolve().parents[3] / "src"
if "src" not in sys.modules:
    source_package = ModuleType("src")
    source_package.__path__ = [str(_SOURCE_ROOT)]
    source_package.__package__ = "src"
    sys.modules["src"] = source_package


def _check_url(value: str) -> None:
    url = make_url(value)
    actual = (url.drivername, url.host, url.port, url.database, url.username)
    if actual != APPROVED:
        raise AssertionError("Refusing database URL outside the exact approved test target")


async def _student_sql_snapshot(
    session: AsyncSession, member_id: UUID
) -> dict[str, tuple[Any, ...]]:
    from src.courses.infra.assessment.database.models import (
        AssignmentAttemptOrm,
        AssignmentEvaluationOrm,
    )
    from src.courses.infra.enrollment.database.models import MemberOrm
    from src.courses.infra.learning.database.models import (
        CourseProgressOrm,
        LessonProgressOrm,
        ModuleProgressOrm,
    )

    member = await session.get(MemberOrm, member_id)
    assert member is not None
    course_progress = list(
        (
            await session.scalars(
                select(CourseProgressOrm).where(CourseProgressOrm.member_id == member_id)
            )
        ).all()
    )
    course_progress_ids = {row.id for row in course_progress}
    module_progress = (
        list(
            (
                await session.scalars(
                    select(ModuleProgressOrm).where(
                        ModuleProgressOrm.course_progress_id.in_(course_progress_ids)
                    )
                )
            ).all()
        )
        if course_progress_ids
        else []
    )
    module_progress_ids = {row.id for row in module_progress}
    lesson_progress = (
        list(
            (
                await session.scalars(
                    select(LessonProgressOrm).where(
                        LessonProgressOrm.module_progress_id.in_(module_progress_ids)
                    )
                )
            ).all()
        )
        if module_progress_ids
        else []
    )
    attempts = list(
        (
            await session.scalars(
                select(AssignmentAttemptOrm).where(AssignmentAttemptOrm.member_id == member_id)
            )
        ).all()
    )
    attempt_ids = {row.id for row in attempts}
    evaluations = (
        list(
            (
                await session.scalars(
                    select(AssignmentEvaluationOrm).where(
                        AssignmentEvaluationOrm.attempt_id.in_(attempt_ids)
                    )
                )
            ).all()
        )
        if attempt_ids
        else []
    )
    return {
        "member": (
            member.id,
            member.course_id,
            member.course_version_id,
            member.role,
            member.user_id,
            member.created_at,
            member.updated_at,
            member.deleted_at,
        ),
        "courseProgress": tuple(
            sorted(
                (
                    row.id,
                    row.member_id,
                    row.course_id,
                    row.progress_percent,
                    row.created_at,
                    row.updated_at,
                    row.deleted_at,
                )
                for row in course_progress
            )
        ),
        "moduleProgress": tuple(
            sorted(
                (
                    row.id,
                    row.course_progress_id,
                    row.module_id,
                    row.created_at,
                    row.updated_at,
                    row.deleted_at,
                )
                for row in module_progress
            )
        ),
        "lessonProgress": tuple(
            sorted(
                (
                    row.id,
                    row.module_progress_id,
                    row.lesson_id,
                    row.theory_completed_at,
                    row.practice_completed_at,
                    row.test_completed_at,
                    row.created_at,
                    row.updated_at,
                    row.deleted_at,
                )
                for row in lesson_progress
            )
        ),
        "attempts": tuple(
            sorted(
                (
                    row.id,
                    row.assignment_id,
                    row.version_id,
                    row.member_id,
                    row.attempt,
                    row.status,
                    row.answers,
                    row.expires_at,
                    row.created_at,
                    row.updated_at,
                    row.deleted_at,
                )
                for row in attempts
            )
        ),
        "evaluations": tuple(
            sorted(
                (
                    row.id,
                    row.attempt_id,
                    row.examiner_type,
                    row.examiner_id,
                    row.status,
                    row.result,
                    row.score,
                    row.feedback,
                    row.completed_at,
                    row.created_at,
                    row.updated_at,
                    row.deleted_at,
                )
                for row in evaluations
            )
        ),
    }


def _install_api_harness(factory, identities):
    """Mount only production routers while avoiding unrelated router discovery/startup."""
    source = Path(__file__).resolve().parents[3] / "src"
    for name, relative in (
        ("src.courses.api", "courses/api"),
        ("src.courses.api.dependencies", "courses/api/dependencies"),
        ("src.courses.api.catalog", "courses/api/catalog"),
        ("src.courses.api.catalog.v1", "courses/api/catalog/v1"),
        ("src.courses.api.enrollment", "courses/api/enrollment"),
        ("src.courses.api.enrollment.v1", "courses/api/enrollment/v1"),
        ("src.courses.api.learning", "courses/api/learning"),
        ("src.courses.api.learning.v1", "courses/api/learning/v1"),
        ("src.courses.api.assessment", "courses/api/assessment"),
        ("src.courses.api.assessment.v1", "courses/api/assessment/v1"),
    ):
        package = ModuleType(name)
        package.__path__ = [str(source / relative)]
        package.__package__ = name
        sys.modules[name] = package

    repos_module = ModuleType("src.courses.api.dependencies.repos")
    sys.modules[repos_module.__name__] = repos_module

    async def get_session():
        async with factory() as session:
            yield session

    async def current_identity():
        return identities["active"]

    async def event_commit(session: AsyncSession = Depends(get_session)):
        async def dispatch(_event: object | None = None) -> None:
            await session.commit()

        return dispatch

    from src.courses.infra.assessment.database.repos.assignment import SqlAssignmentRepository
    from src.courses.infra.assessment.database.repos.attempt import SqlAssignmentAttemptRepository
    from src.courses.infra.assessment.database.repos.evaluation import (
        SqlAssignmentEvaluationRepository,
    )
    from src.courses.infra.assessment.database.repos.version import SqlAssignmentVersionRepository
    from src.courses.infra.catalog.database.repos.course import SqlCourseRepository
    from src.courses.infra.catalog.database.repos.lesson import SqlLessonRepository
    from src.courses.infra.catalog.database.repos.module import SqlModuleRepository
    from src.courses.infra.catalog.database.repos.version import SqlCourseVersionRepository
    from src.courses.infra.enrollment.database.repos.member import SqlMemberRepository
    from src.courses.infra.learning.database.repos.course_progress import (
        SqlCourseProgressRepository,
    )
    from src.courses.infra.learning.database.repos.lesson_progress import (
        SqlLessonProgressRepository,
    )
    from src.courses.infra.learning.database.repos.module_progress import (
        SqlModuleProgressRepository,
    )

    providers = {
        "get_course_repo": SqlCourseRepository,
        "get_course_version_repo": SqlCourseVersionRepository,
        "get_module_repo": SqlModuleRepository,
        "get_lesson_repo": SqlLessonRepository,
        "get_member_repo": SqlMemberRepository,
        "get_assignment_repo": SqlAssignmentRepository,
        "get_assignment_version_repo": SqlAssignmentVersionRepository,
        "get_assignment_attempt_repo": SqlAssignmentAttemptRepository,
        "get_assignment_evaluation_repo": SqlAssignmentEvaluationRepository,
        "get_course_progress_repo": SqlCourseProgressRepository,
        "get_module_progress_repo": SqlModuleProgressRepository,
        "get_lesson_progress_repo": SqlLessonProgressRepository,
    }
    for provider_name, repository_type in providers.items():

        async def provider(session: AsyncSession = Depends(get_session), _type=repository_type):
            return _type(session)

        setattr(repos_module, provider_name, provider)
    from typing import Any as TypingAny

    from src.courses.domain.assessment.enums import UnitType

    globals()["UnitType"] = UnitType

    def get_unit_repo(
        unit_type: UnitType,
        course_repo: repos_module.CourseRepoDep,
        module_repo: repos_module.ModuleRepoDep,
        lesson_repo: repos_module.LessonRepoDep,
    ):
        return {
            UnitType.COURSE: course_repo,
            UnitType.MODULE: module_repo,
            UnitType.LESSON: lesson_repo,
        }[unit_type]

    repos_module.get_unit_repo = get_unit_repo
    for alias, provider_name in (
        ("CourseRepoDep", "get_course_repo"),
        ("CourseVersionRepoDep", "get_course_version_repo"),
        ("ModuleRepoDep", "get_module_repo"),
        ("LessonRepoDep", "get_lesson_repo"),
        ("MemberRepoDep", "get_member_repo"),
        ("AssignmentRepoDep", "get_assignment_repo"),
        ("VersionRepoDep", "get_assignment_version_repo"),
        ("AttemptRepoDep", "get_assignment_attempt_repo"),
        ("EvaluationRepoDep", "get_assignment_evaluation_repo"),
        ("CourseProgressRepoDep", "get_course_progress_repo"),
        ("ModuleProgressRepoDep", "get_module_progress_repo"),
        ("LessonProgressRepoDep", "get_lesson_progress_repo"),
    ):
        setattr(
            repos_module,
            alias,
            Annotated[TypingAny, Depends(getattr(repos_module, provider_name))],
        )
    repos_module.UnitRepoDep = Annotated[TypingAny, Depends(get_unit_repo)]
    repos_module.InvitationRepoDep = TypingAny
    repos_module.TheorySessionRepoDep = TypingAny

    external_apis = ModuleType("src.courses.infra.enrollment.external_apis")
    external_apis.IAMClient = object
    external_apis.invite_user_in_organization = object()
    sys.modules[external_apis.__name__] = external_apis
    external_services = ModuleType("src.courses.infra.services")
    external_services.course_client = object()
    sys.modules[external_services.__name__] = external_services

    shared = ModuleType("src.shared.dependencies")
    shared.__path__ = []
    shared.DBSession = Annotated[AsyncSession, Depends(get_session)]
    shared.EventDispatcherDep = Annotated[Any, Depends(event_commit)]
    shared.EventPublisherDep = Annotated[Any, Depends(event_commit)]
    sys.modules["src.shared.dependencies"] = shared
    database_deps = ModuleType("src.shared.dependencies.database")
    database_deps.DBSession = shared.DBSession
    database_deps.EventDispatcherDep = shared.EventDispatcherDep
    sys.modules[database_deps.__name__] = database_deps

    # Keep permission guards real while allowing the test identity to be selected per request.
    import src.iam.dependencies as iam_dependencies
    from src.iam.dependencies import get_current_identity
    from src.iam.dependencies import identity as identity_module

    original_identity_dependency = get_current_identity
    identity_module.get_current_identity = current_identity
    identity_module.CurrentIdentity = Annotated[Any, Depends(current_identity)]
    iam_dependencies.get_current_identity = current_identity
    iam_dependencies.CurrentIdentity = identity_module.CurrentIdentity
    # Require explicit production policies to be registered for resource checks.
    from fastapi import APIRouter

    import src.courses.application.assessment.policies
    import src.courses.application.catalog.policies
    from src.courses.api.assessment.v1.assignment import router as assignment_router
    from src.courses.api.assessment.v1.attempt import router as attempt_router
    from src.courses.api.assessment.v1.evaluation import router as evaluation_router
    from src.courses.api.catalog.v1.course import router as course_router
    from src.courses.api.catalog.v1.lesson import router as lesson_router
    from src.courses.api.catalog.v1.module import router as module_router
    from src.courses.api.catalog.v1.versions import router as versions_router
    from src.courses.api.enrollment.v1.members import router as members_router
    from src.courses.api.learning.v1.course import learning_router
    from src.courses.api.learning.v1.course import router as course_progress_router
    from src.courses.api.learning.v1.lesson import router as lesson_progress_router
    from src.courses.api.learning.v1.module import router as module_progress_router
    from src.shared.api.exception_handler import setup_exception_handlers

    progress_router = APIRouter(prefix="/progress")
    progress_router.include_router(course_progress_router)
    progress_router.include_router(module_progress_router)
    progress_router.include_router(lesson_progress_router)
    app = FastAPI()
    setup_exception_handlers(app)
    for router in (
        course_router,
        versions_router,
        module_router,
        lesson_router,
        members_router,
        learning_router,
        progress_router,
        assignment_router,
        attempt_router,
        evaluation_router,
    ):
        app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[original_identity_dependency] = current_identity
    app.dependency_overrides[current_identity] = current_identity
    for provider_name in providers:
        provider = getattr(repos_module, provider_name)
        app.dependency_overrides[provider] = provider
    app.dependency_overrides[get_session] = get_session
    return app


async def _run(database_url: str) -> None:
    _check_url(database_url)
    source_package = ModuleType("src")
    source_package.__path__ = [str(_SOURCE_ROOT)]
    source_package.__package__ = "src"
    sys.modules["src"] = source_package
    sys.modules.update(_MODEL_MODULES)
    schema = f"cv_acceptance_{uuid4().hex}"
    engine = create_async_engine(database_url, pool_size=8, max_overflow=0)
    isolated = engine.execution_options(schema_translate_map={None: schema})
    created = False
    try:
        async with engine.begin() as conn:
            await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
        created = True
        async with isolated.begin() as conn:
            await conn.run_sync(lambda sync: Base.metadata.create_all(sync))
        factory = async_sessionmaker(isolated, expire_on_commit=False)
        from src.courses.domain.permissions.assessment import READ_REVIEW, REVIEW
        from src.courses.domain.permissions.courses import CREATE, DELETE, READ, UPDATE
        from src.iam.application.dtos import Identity, IdentityType

        org_id = uuid4()
        teacher = Identity(
            id=uuid4(),
            type=IdentityType.USER,
            organization_id=org_id,
            permissions=frozenset(
                {CREATE.code, READ.code, UPDATE.code, DELETE.code, READ_REVIEW.code, REVIEW.code}
            ),
            roles=frozenset(),
        )
        student_a = Identity(
            id=uuid4(),
            type=IdentityType.USER,
            organization_id=org_id,
            permissions=frozenset({READ.code}),
            roles=frozenset(),
        )
        student_b = Identity(
            id=uuid4(),
            type=IdentityType.USER,
            organization_id=org_id,
            permissions=frozenset({READ.code}),
            roles=frozenset(),
        )
        student_c = Identity(
            id=uuid4(),
            type=IdentityType.USER,
            organization_id=org_id,
            permissions=frozenset({READ.code}),
            roles=frozenset(),
        )
        identities = {
            "active": teacher,
            "teacher": teacher,
            "A": student_a,
            "B": student_b,
            "C": student_c,
        }
        app = _install_api_harness(factory, identities)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            created_course = await client.post(
                "/api/v1/courses", json={"title": "v1 program", "description": "first"}
            )
            assert created_course.status_code == 201, created_course.text
            result = created_course.json()
            course_id, v1_id = UUID(result["courseId"]), UUID(result["versionId"])
            async with factory() as verify:
                from src.courses.infra.catalog.database.models import CourseOrm, CourseVersionOrm

                course = await verify.get(CourseOrm, course_id)
                version = await verify.get(CourseVersionOrm, v1_id)
                assert course and version and version.version == 1 and version.status == "draft"

            module_response = await client.post(
                f"/api/v1/courses/{course_id}/versions/{v1_id}/modules",
                json={"title": "v1 module", "description": "", "learningObjectives": ["learn"]},
            )
            assert module_response.status_code == 201, module_response.text
            module_v1_id = UUID(module_response.json()["id"])
            lesson_response = await client.post(
                f"/api/v1/lessons/{module_v1_id}",
                json={
                    "title": "v1 lesson",
                    "description": "theory v1",
                    "learningObjectives": ["objective-v1"],
                    "contentBlocks": [{"content_type": "text", "md_content": "v1 theory"}],
                },
            )
            assert lesson_response.status_code == 201, lesson_response.text
            lesson_v1_id = UUID(lesson_response.json()["id"])
            availability = await client.patch(
                f"/api/v1/courses/{course_id}/settings",
                json={"visibility": "public", "enrollmentMode": "open"},
            )
            assert availability.status_code == 200, availability.text
            program_settings = await client.patch(
                f"/api/v1/courses/{course_id}/versions/{v1_id}/settings",
                json={"completionPolicy": "all_lessons"},
            )
            assert program_settings.status_code == 200, program_settings.text
            assignments_v1 = await client.patch(
                f"/api/v1/courses/{course_id}/versions/{v1_id}/assignment-settings",
                json={
                    "practiceEnabled": True,
                    "testsEnabled": False,
                    "evaluationPolicy": "teacher_only",
                },
            )
            assert assignments_v1.status_code == 200, assignments_v1.text
            assignment_created = await client.post(
                f"/api/v1/assignments/{course_id}/versions/{v1_id}/type/lesson/unit/{lesson_v1_id}",
                json={
                    "type": "practice",
                    "title": "v1 practice",
                    "description": "v1 grading rubric",
                    "content": {
                        "type": "practice",
                        "instructions": "Complete the task",
                        "tasks": ["Explain the concept"],
                        "evaluationCriteria": ["Correctness"],
                        "submissionInstructions": "Upload or describe work",
                    },
                    "rules": {"required": True, "maxScore": 10, "minScore": 5, "maxAttempts": 4},
                },
            )
            assert assignment_created.status_code == 201, assignment_created.text
            assignment_v1_id = UUID(assignment_created.json()["assignment"]["id"])
            assignment_publish = await client.patch(
                f"/api/v1/assignments/{assignment_v1_id}/type/lesson/unit/{lesson_v1_id}/publish"
            )
            assert assignment_publish.status_code == 200, assignment_publish.text
            publish_v1 = await client.post(f"/api/v1/courses/{course_id}/versions/{v1_id}/publish")
            assert publish_v1.status_code == 200, publish_v1.text
            assert UUID(publish_v1.json()["id"]) == v1_id
            identities["active"] = student_a
            enroll_a = await client.post(f"/api/v1/members/{course_id}/enroll")
            assert enroll_a.status_code == 201, enroll_a.text
            member_a_id = UUID(enroll_a.json()["id"])
            async with factory() as verify:
                member_a = await verify.get(_enrollment_models.MemberOrm, member_a_id)
                assert member_a is not None
                assert member_a.user_id == student_a.id
                assert member_a.course_id == course_id
                assert member_a.course_version_id == v1_id
            progress_course = await client.post(f"/api/v1/progress/courses/{course_id}")
            assert progress_course.status_code == 201, progress_course.text
            progress_module = await client.post(
                f"/api/v1/progress/courses/{course_id}/modules/{module_v1_id}"
            )
            assert progress_module.status_code == 201, progress_module.text
            progress_lesson = await client.post(
                f"/api/v1/progress/module/{module_v1_id}/lessons/{lesson_v1_id}"
            )
            assert progress_lesson.status_code == 201, progress_lesson.text
            theory_done = await client.patch(f"/api/v1/progress/lessons/{lesson_v1_id}")
            assert theory_done.status_code == 200, theory_done.text
            learning_v1 = await client.get(f"/api/v1/courses/{course_id}/learning")
            assert learning_v1.status_code == 200, learning_v1.text
            assert learning_v1.json()["title"] == "v1 program"

            unfinished_start = await client.post(
                f"/api/v1/attempts/unit/{lesson_v1_id}/unit-type/lesson/assignment-type/practice"
            )
            assert unfinished_start.status_code == 200, unfinished_start.text
            unfinished_attempt_id = UUID(unfinished_start.json()["attemptId"])
            submit_first = await client.post(
                f"/api/v1/attempts/{unfinished_attempt_id}/unit/{lesson_v1_id}/unit-type/lesson/submit",
                json={"type": "practice", "storedObjectId": str(uuid4())},
            )
            assert submit_first.status_code == 202, submit_first.text
            identities["active"] = teacher
            evaluation = await client.post(
                f"/api/v1/courses/{course_id}/evaluations/{unfinished_attempt_id}",
                json={"result": "passed", "score": 8, "feedback": "Good"},
            )
            assert evaluation.status_code == 201, evaluation.text
            evaluation_id = UUID(evaluation.json()["id"])
            identities["active"] = student_a
            active_start = await client.post(
                f"/api/v1/attempts/unit/{lesson_v1_id}/unit-type/lesson/assignment-type/practice"
            )
            assert active_start.status_code == 200, active_start.text
            second_attempt_id = UUID(active_start.json()["attemptId"])
            assert second_attempt_id != unfinished_attempt_id
            submit_second = await client.post(
                f"/api/v1/attempts/{second_attempt_id}/unit/{lesson_v1_id}/unit-type/lesson/submit",
                json={"type": "practice", "storedObjectId": str(uuid4())},
            )
            assert submit_second.status_code == 202, submit_second.text
            third_start = await client.post(
                f"/api/v1/attempts/unit/{lesson_v1_id}/unit-type/lesson/assignment-type/practice"
            )
            assert third_start.status_code == 200, third_start.text
            active_attempt_id = UUID(third_start.json()["attemptId"])
            assert active_attempt_id not in {unfinished_attempt_id, second_attempt_id}
            identities["active"] = teacher
            async with factory() as verify:
                from src.courses.infra.assessment.database.models import (
                    AssignmentAttemptOrm,
                    AssignmentEvaluationOrm,
                )

                before_publish_snapshot = {
                    "studentSql": await _student_sql_snapshot(verify, member_a_id),
                    "courseProgress": str(progress_course.json()["id"]),
                    "lessonProgress": str(progress_lesson.json()["id"]),
                    "attempts": tuple(
                        sorted(
                            (item.id, item.status, item.version_id, item.attempt)
                            for item in (
                                await verify.scalars(
                                    select(AssignmentAttemptOrm).where(
                                        AssignmentAttemptOrm.member_id == member_a_id
                                    )
                                )
                            ).all()
                        )
                    ),
                    "evaluations": tuple(
                        sorted(
                            (item.id, item.score, item.result)
                            for item in (
                                await verify.scalars(
                                    select(AssignmentEvaluationOrm).where(
                                        AssignmentEvaluationOrm.attempt_id == unfinished_attempt_id
                                    )
                                )
                            ).all()
                        )
                    ),
                }
                assert len(before_publish_snapshot["attempts"]) == 3
                assert len(before_publish_snapshot["evaluations"]) == 1
                student_a_before_v2_creation = before_publish_snapshot["studentSql"]
            identities["active"] = teacher
            create_v2 = await client.post(
                f"/api/v1/courses/{course_id}/versions",
                json={
                    "sourceVersionId": str(v1_id),
                    "title": "v2 program",
                    "description": "second",
                },
            )
            assert create_v2.status_code == 201, create_v2.text
            v2_id = UUID(create_v2.json()["id"])
            assert create_v2.json()["version"] == 2
            from src.courses.infra.catalog.database.models import LessonOrm, ModuleOrm

            async with factory() as verify:
                v1_original = await verify.get(LessonOrm, lesson_v1_id)
                assert v1_original is not None
                v1_snapshot = (
                    v1_original.title,
                    v1_original.content_blocks,
                    v1_original.module_id,
                )
                v2_modules = list(
                    (
                        await verify.scalars(
                            select(ModuleOrm).where(ModuleOrm.course_version_id == v2_id)
                        )
                    ).all()
                )
                assert len(v2_modules) == 1
                module_v2_id = v2_modules[0].id
                v2_lessons = list(
                    (
                        await verify.scalars(
                            select(LessonOrm).where(LessonOrm.module_id == module_v2_id)
                        )
                    ).all()
                )
                assert len(v2_lessons) == 1
                lesson_v2_id = v2_lessons[0].id
                assert lesson_v2_id != lesson_v1_id
                assert v2_lessons[0].title == "v1 lesson"
            identities["active"] = teacher
            added_module = await client.post(
                f"/api/v1/courses/{course_id}/versions/{v2_id}/modules",
                json={"title": "added module", "description": "", "learningObjectives": []},
            )
            assert added_module.status_code == 201, added_module.text
            added_module_id = UUID(added_module.json()["id"])
            added_lesson = await client.post(
                f"/api/v1/lessons/{added_module_id}",
                json={
                    "title": "temporary lesson",
                    "description": "",
                    "learningObjectives": [],
                    "contentBlocks": [{"content_type": "text", "md_content": "temporary"}],
                },
            )
            assert added_lesson.status_code == 201, added_lesson.text
            temporary_lesson_id = UUID(added_lesson.json()["id"])
            edited_lesson = await client.patch(
                f"/api/v1/lessons/{temporary_lesson_id}",
                json={
                    "title": "edited v2 lesson",
                    "contentBlocks": [{"content_type": "text", "md_content": "edited v2 theory"}],
                },
            )
            assert edited_lesson.status_code == 200, edited_lesson.text
            deleted_lesson = await client.delete(f"/api/v1/lessons/{temporary_lesson_id}")
            assert deleted_lesson.status_code == 204, deleted_lesson.text
            deleted_module = await client.delete(
                f"/api/v1/courses/{course_id}/versions/{v2_id}/modules/{added_module_id}"
            )
            assert deleted_module.status_code == 204, deleted_module.text
            copied_module = await client.post(
                f"/api/v1/courses/{course_id}/versions/{v2_id}/modules/copy",
                json={"sourceModuleId": str(module_v1_id)},
            )
            assert copied_module.status_code == 201, copied_module.text
            copied_module_id = UUID(copied_module.json()["id"])
            assert copied_module_id != module_v1_id
            moved_module = await client.patch(
                f"/api/v1/courses/{course_id}/versions/{v2_id}/modules/{copied_module_id}/move",
                json={"position": {"beforeId": str(module_v2_id)}},
            )
            assert moved_module.status_code == 200, moved_module.text
            async with factory() as verify:
                moved_order = list(
                    (
                        await verify.scalars(
                            select(ModuleOrm)
                            .where(ModuleOrm.course_version_id == v2_id)
                            .order_by(ModuleOrm.rank)
                        )
                    ).all()
                )
                assert [row.id for row in moved_order] == [copied_module_id, module_v2_id]
                assert all(row.course_version_id == v2_id for row in moved_order)
            restored_order_response = await client.patch(
                f"/api/v1/courses/{course_id}/versions/{v2_id}/modules/{copied_module_id}/move",
                json={"position": {"afterId": str(module_v2_id)}},
            )
            assert restored_order_response.status_code == 200, restored_order_response.text
            async with factory() as verify:
                ordered_modules = list(
                    (
                        await verify.scalars(
                            select(ModuleOrm)
                            .where(ModuleOrm.course_version_id == v2_id)
                            .order_by(ModuleOrm.rank)
                        )
                    ).all()
                )
                assert [row.id for row in ordered_modules] == [module_v2_id, copied_module_id]
                assert all(row.course_version_id == v2_id for row in ordered_modules)
                assert ordered_modules[0].rank < ordered_modules[1].rank
            settings_v2 = await client.patch(
                f"/api/v1/courses/{course_id}/versions/{v2_id}/settings",
                json={"completionPolicy": "all_lessons", "navigationPolicy": "sequential"},
            )
            assert settings_v2.status_code == 200, settings_v2.text
            assignment_settings_v2 = await client.patch(
                f"/api/v1/courses/{course_id}/versions/{v2_id}/assignment-settings",
                json={
                    "practiceEnabled": True,
                    "testsEnabled": False,
                    "evaluationPolicy": "teacher_only",
                },
            )
            assert assignment_settings_v2.status_code == 200, assignment_settings_v2.text
            async with factory() as verify:
                cloned_assignment = await verify.scalar(
                    select(_assessment_models.AssignmentOrm).where(
                        _assessment_models.AssignmentOrm.course_version_id == v2_id,
                        _assessment_models.AssignmentOrm.unit_id == lesson_v2_id,
                    )
                )
                assert cloned_assignment is not None
                assignment_v2_id = cloned_assignment.id
                source_revision = await verify.scalar(
                    select(_assessment_models.AssignmentVersionOrm).where(
                        _assessment_models.AssignmentVersionOrm.assignment_id == assignment_v1_id
                    )
                )
                assert source_revision is not None
            revision_v2 = await client.post(
                f"/api/v1/assignments/{assignment_v2_id}/versions",
                json={
                    "title": "v2 practice",
                    "description": "v2 grading rubric",
                    "content": {
                        "type": "practice",
                        "instructions": "Complete the revised task",
                        "tasks": ["Explain and compare"],
                        "evaluationCriteria": ["Correctness", "Reasoning"],
                        "submissionInstructions": "Submit work",
                    },
                    "rules": {"required": True, "maxScore": 20, "minScore": 10, "maxAttempts": 3},
                },
            )
            assert revision_v2.status_code == 201, revision_v2.text
            settings_policy_trial = await client.patch(
                f"/api/v1/courses/{course_id}/versions/{v2_id}/settings",
                json={"completionPolicy": "all_assignments"},
            )
            assert settings_policy_trial.status_code == 200, settings_policy_trial.text
            unsupported_policy_publish = await client.post(
                f"/api/v1/courses/{course_id}/versions/{v2_id}/publish"
            )
            assert unsupported_policy_publish.status_code == 400, unsupported_policy_publish.text
            assert "Unsupported completion policy" in unsupported_policy_publish.text
            async with factory() as verify:
                course_policy_rejected = await verify.get(CourseOrm, course_id)
                draft_policy_rejected = await verify.get(CourseVersionOrm, v2_id)
                assert course_policy_rejected is not None
                assert draft_policy_rejected is not None
                assert course_policy_rejected.published_version_id == v1_id
                assert draft_policy_rejected.status == "draft"
                assert (
                    draft_policy_rejected.course_settings["completion_policy"] == "all_assignments"
                )
            reset_policy = await client.patch(
                f"/api/v1/courses/{course_id}/versions/{v2_id}/settings",
                json={"completionPolicy": "all_lessons", "navigationPolicy": "sequential"},
            )
            assert reset_policy.status_code == 200, reset_policy.text
            async with factory() as verify:
                from src.courses.infra.catalog.database.models import CourseVersionOrm

                v1_original = await verify.get(LessonOrm, lesson_v1_id)
                v1_settings_before_publish = await verify.get(CourseVersionOrm, v1_id)
                v1_tree_before_publish = tuple(
                    sorted(
                        (row.id, row.course_version_id, row.title, row.rank)
                        for row in (
                            await verify.scalars(
                                select(ModuleOrm).where(ModuleOrm.course_version_id == v1_id)
                            )
                        ).all()
                    )
                )
                v1_lessons_before_publish = tuple(
                    sorted(
                        (row.id, row.module_id, row.title, row.rank, row.content_blocks)
                        for row in (
                            await verify.scalars(
                                select(LessonOrm)
                                .join(ModuleOrm)
                                .where(ModuleOrm.course_version_id == v1_id)
                            )
                        ).all()
                    )
                )
                assert v1_original is not None
                assert v1_settings_before_publish is not None
                v1_settings_snapshot = (
                    v1_settings_before_publish.course_settings,
                    v1_settings_before_publish.assignment_settings,
                )
                assert (
                    v1_original.title,
                    v1_original.content_blocks,
                    v1_original.module_id,
                ) == v1_snapshot
                v2_copy = await verify.get(LessonOrm, lesson_v2_id)
                assert v2_copy is not None and v2_copy.module_id == module_v2_id
                temp_row = await verify.get(LessonOrm, temporary_lesson_id)
                assert temp_row is None
                copy_row = await verify.get(ModuleOrm, copied_module_id)
                assert copy_row is not None and copy_row.course_version_id == v2_id
                latest_v2 = await verify.scalar(
                    select(_assessment_models.AssignmentVersionOrm)
                    .where(
                        _assessment_models.AssignmentVersionOrm.assignment_id == assignment_v2_id,
                        _assessment_models.AssignmentVersionOrm.deleted_at.is_(None),
                    )
                    .order_by(_assessment_models.AssignmentVersionOrm.version.desc())
                )
                source_after_v2 = await verify.get(
                    _assessment_models.AssignmentVersionOrm, source_revision.id
                )
                assert latest_v2 is not None and latest_v2.version == 2
                assert latest_v2.rules["max_score"] == 20
                assert source_after_v2 is not None and source_after_v2.rules["max_score"] == 10
            async with factory() as verify:
                student_a_before_publish = await _student_sql_snapshot(verify, member_a_id)
            publish_v2 = await client.post(f"/api/v1/courses/{course_id}/versions/{v2_id}/publish")
            assert publish_v2.status_code == 200, publish_v2.text
            assert UUID(publish_v2.json()["id"]) == v2_id
            legacy_edit_after_publish = await client.patch(
                f"/api/v1/lessons/{lesson_v1_id}", json={"title": "should remain v1"}
            )
            assert legacy_edit_after_publish.status_code == 409, legacy_edit_after_publish.text
            assert legacy_edit_after_publish.json()["error"]["code"] == "INVALID_STATE"
            assert legacy_edit_after_publish.json()["error"]["message"] == (
                "Materials can only be changed in a draft program"
            )
            assert legacy_edit_after_publish.json()["error"]["details"] is None
            new_endpoint_edit_after_publish = await client.patch(
                f"/api/v1/courses/{course_id}/versions/{v2_id}/modules/{module_v2_id}",
                json={"title": "should remain published"},
            )
            assert new_endpoint_edit_after_publish.status_code == 409, (
                new_endpoint_edit_after_publish.text
            )
            assert new_endpoint_edit_after_publish.json()["error"]["code"] == "INVALID_STATE"
            assert new_endpoint_edit_after_publish.json()["error"]["details"] is None
            legacy_availability_patch = await client.patch(
                f"/api/v1/courses/{course_id}/settings",
                json={"visibility": "public", "enrollmentMode": "open"},
            )
            assert legacy_availability_patch.status_code == 200, legacy_availability_patch.text
            legacy_assignment_edit = await client.post(
                f"/api/v1/assignments/{assignment_v1_id}/versions",
                json={
                    "title": "forbidden archived revision",
                    "description": "must not mutate archived v1",
                    "content": {
                        "type": "practice",
                        "instructions": "test",
                        "tasks": ["test"],
                        "evaluationCriteria": ["test"],
                        "submissionInstructions": "test",
                    },
                    "rules": {"required": True, "maxScore": 10, "minScore": 5, "maxAttempts": 4},
                },
            )
            assert legacy_assignment_edit.status_code == 409, legacy_assignment_edit.text
            assert legacy_assignment_edit.json()["error"]["code"] == "INVALID_STATE"
            assert legacy_assignment_edit.json()["error"]["details"] is None
            course_availability_after_publish = await client.get(
                f"/api/v1/courses/{course_id}/settings"
            )
            assert course_availability_after_publish.status_code == 200
            assert course_availability_after_publish.json() == {
                "visibility": "public",
                "enrollmentMode": "open",
            }
            async with factory() as verify:
                from src.courses.infra.catalog.database.models import CourseOrm, CourseVersionOrm

                course_after_v2 = await verify.get(CourseOrm, course_id)
                version1_after_v2 = await verify.get(CourseVersionOrm, v1_id)
                version2_after_v2 = await verify.get(CourseVersionOrm, v2_id)
                member_a_after_v2 = await verify.get(_enrollment_models.MemberOrm, member_a_id)
                attempt_rows_after_v2 = await verify.scalars(
                    select(AssignmentAttemptOrm).where(
                        AssignmentAttemptOrm.member_id == member_a_id
                    )
                )
                attempts_after_v2 = tuple(
                    sorted(
                        (item.id, item.status, item.version_id, item.attempt)
                        for item in attempt_rows_after_v2.all()
                    )
                )
                evaluation_rows_after_v2 = await verify.scalars(
                    select(AssignmentEvaluationOrm).where(
                        AssignmentEvaluationOrm.attempt_id == unfinished_attempt_id
                    )
                )
                evaluations_after_v2 = tuple(
                    sorted(
                        (item.id, item.score, item.result)
                        for item in evaluation_rows_after_v2.all()
                    )
                )
                student_a_after_publish = await _student_sql_snapshot(verify, member_a_id)
                student_sql_after_v2 = student_a_after_publish
                progress_after_v2 = await verify.get(
                    _learning_models.LessonProgressOrm, UUID(progress_lesson.json()["id"])
                )
                assert course_after_v2 and course_after_v2.published_version_id == v2_id
                assert version1_after_v2 and version1_after_v2.status == "archived"
                assert version2_after_v2 and version2_after_v2.status == "published"
                assert member_a_after_v2 and member_a_after_v2.course_version_id == v1_id
                assert (
                    version1_after_v2.course_settings,
                    version1_after_v2.assignment_settings,
                ) == v1_settings_snapshot
                tree_after_publish = tuple(
                    sorted(
                        (row.id, row.course_version_id, row.title, row.rank)
                        for row in (
                            await verify.scalars(
                                select(ModuleOrm).where(ModuleOrm.course_version_id == v1_id)
                            )
                        ).all()
                    )
                )
                lessons_after_publish = tuple(
                    sorted(
                        (row.id, row.module_id, row.title, row.rank, row.content_blocks)
                        for row in (
                            await verify.scalars(
                                select(LessonOrm)
                                .join(ModuleOrm)
                                .where(ModuleOrm.course_version_id == v1_id)
                            )
                        ).all()
                    )
                )
                assert tree_after_publish == v1_tree_before_publish
                assert lessons_after_publish == v1_lessons_before_publish
                assert student_a_before_v2_creation == student_a_before_publish
                assert student_a_before_publish == student_a_after_publish
                assert student_sql_after_v2 == student_a_before_publish
                assert attempts_after_v2 == before_publish_snapshot["attempts"]
                assert evaluations_after_v2 == before_publish_snapshot["evaluations"]
                assert progress_after_v2 is not None
                assert progress_after_v2.theory_completed_at is not None
                assert progress_lesson.json()["id"] == before_publish_snapshot["lessonProgress"]
            identities["active"] = student_a
            learning_after_v2 = await client.get(f"/api/v1/courses/{course_id}/learning")
            assert learning_after_v2.status_code == 200, learning_after_v2.text
            assert learning_after_v2.json()["title"] == "v1 program"
            identities["active"] = teacher
            teacher_attempt = await client.get(
                f"/api/v1/attempts/{unfinished_attempt_id}/courses/{course_id}"
            )
            assert teacher_attempt.status_code == 200, teacher_attempt.text
            teacher_evaluation = await client.get(
                f"/api/v1/courses/{course_id}/evaluations/{evaluation_id}"
            )
            assert teacher_evaluation.status_code == 200, teacher_evaluation.text
            assert teacher_evaluation.json()["score"] == 8
            identities["active"] = student_a
            continue_attempt = await client.get(
                f"/api/v1/attempts/{active_attempt_id}/my/courses/{course_id}"
            )
            assert continue_attempt.status_code == 200, continue_attempt.text
            next_attempt = await client.post(
                f"/api/v1/attempts/unit/{lesson_v1_id}/unit-type/lesson/assignment-type/practice"
            )
            assert next_attempt.status_code == 200, next_attempt.text
            assert UUID(next_attempt.json()["attemptId"]) == active_attempt_id
            submit_continued = await client.post(
                f"/api/v1/attempts/{active_attempt_id}/unit/{lesson_v1_id}/unit-type/lesson/submit",
                json={"type": "practice", "storedObjectId": str(uuid4())},
            )
            assert submit_continued.status_code == 202, submit_continued.text
            identities["active"] = teacher
            evaluation_a3 = await client.post(
                f"/api/v1/courses/{course_id}/evaluations/{active_attempt_id}",
                json={"result": "passed", "score": 7, "feedback": "Reviewed after v1 archive"},
            )
            assert evaluation_a3.status_code == 201, evaluation_a3.text
            evaluation_a3_id = UUID(evaluation_a3.json()["id"])
            async with factory() as verify:
                graded_a3 = await verify.get(AssignmentAttemptOrm, active_attempt_id)
                evaluation_a3_row = await verify.get(AssignmentEvaluationOrm, evaluation_a3_id)
                assert graded_a3 is not None and graded_a3.version_id == source_revision.id
                assert graded_a3.status == "submitted"
                assert evaluation_a3_row is not None
                assert evaluation_a3_row.attempt_id == active_attempt_id
                assert evaluation_a3_row.score == 7
            identities["active"] = student_a
            fresh_attempt = await client.post(
                f"/api/v1/attempts/unit/{lesson_v1_id}/unit-type/lesson/assignment-type/practice"
            )
            assert fresh_attempt.status_code == 200, fresh_attempt.text
            attempt_a4_id = UUID(fresh_attempt.json()["attemptId"])
            assert attempt_a4_id != active_attempt_id
            async with factory() as verify:
                attempt_a4 = await verify.get(AssignmentAttemptOrm, attempt_a4_id)
                assert attempt_a4 is not None
                assert attempt_a4.member_id == member_a_id
                assert attempt_a4.version_id == source_revision.id
                assert attempt_a4.attempt == 4
            identities["active"] = student_b
            enroll_b = await client.post(f"/api/v1/members/{course_id}/enroll")
            assert enroll_b.status_code == 201, enroll_b.text
            member_b_id = UUID(enroll_b.json()["id"])
            async with factory() as verify:
                member_b = await verify.get(_enrollment_models.MemberOrm, member_b_id)
                assert member_b is not None and member_b.course_version_id == v2_id
                assignments_v2 = list(
                    (
                        await verify.scalars(
                            select(_assessment_models.AssignmentOrm).where(
                                _assessment_models.AssignmentOrm.course_version_id == v2_id
                            )
                        )
                    ).all()
                )
                assert len(assignments_v2) == 2
                versioned_assignment = next(
                    item for item in assignments_v2 if item.unit_id == lesson_v2_id
                )
                assignment_v2_id = versioned_assignment.id
                assignment_v2_unit_id = versioned_assignment.unit_id
                copied_lesson_v2_id = await verify.scalar(
                    select(LessonOrm.id).where(LessonOrm.module_id == copied_module_id)
                )
                assert copied_lesson_v2_id is not None
            learning_b = await client.get(f"/api/v1/courses/{course_id}/learning")
            assert learning_b.status_code == 200, learning_b.text
            learning_b_payload = learning_b.json()
            assert learning_b_payload["title"] == "v2 program"
            assert learning_b_payload["versionId"] == str(v2_id)
            assert learning_b_payload["version"] == 2
            assert learning_b_payload["courseSettings"] == {
                "navigationPolicy": "sequential",
                "completionPolicy": "all_lessons",
                "mentorEnabled": True,
            }
            assert learning_b_payload["assignmentSettings"] == {
                "creationPolicy": "teacher_only",
                "evaluationPolicy": "teacher_only",
                "autoGenerateMissing": False,
                "practiceEnabled": True,
                "testsEnabled": False,
                "poolSize": 1,
            }
            assert [item["id"] for item in learning_b_payload["modules"]] == [
                str(module_v2_id),
                str(copied_module_id),
            ]
            learning_b_lessons = {
                item["id"]: [lesson["id"] for lesson in item["lessons"]]
                for item in learning_b_payload["modules"]
            }
            assert learning_b_lessons == {
                str(module_v2_id): [str(lesson_v2_id)],
                str(copied_module_id): [str(copied_lesson_v2_id)],
            }
            visible_material_ids = {item["id"] for item in learning_b_payload["modules"]} | {
                lesson_id for lesson_ids in learning_b_lessons.values() for lesson_id in lesson_ids
            }
            assert str(module_v1_id) not in visible_material_ids
            assert str(lesson_v1_id) not in visible_material_ids
            async with factory() as verify:
                version_b = await verify.get(CourseVersionOrm, v2_id)
                assert version_b is not None
                assert version_b.course_settings == {
                    "navigation_policy": "sequential",
                    "completion_policy": "all_lessons",
                    "mentor_enabled": True,
                }
                assert version_b.assignment_settings["evaluation_policy"] == "teacher_only"
                assert version_b.assignment_settings["practice_enabled"] is True
                tree_b_modules = list(
                    (
                        await verify.scalars(
                            select(ModuleOrm.id).where(ModuleOrm.course_version_id == v2_id)
                        )
                    ).all()
                )
                assert len(tree_b_modules) == 2
                visible_lesson_count = await verify.scalar(
                    select(func.count(LessonOrm.id)).where(LessonOrm.module_id.in_(tree_b_modules))
                )
                assert visible_lesson_count == 2
            attempt_b = await client.post(
                f"/api/v1/attempts/unit/{assignment_v2_unit_id}/unit-type/lesson/assignment-type/practice"
            )
            assert attempt_b.status_code == 200, attempt_b.text
            attempt_b_id = UUID(attempt_b.json()["attemptId"])
            assert UUID(attempt_b.json()["version"]["assignmentId"]) == assignment_v2_id
            assert attempt_b.json()["version"]["version"] == 2
            identities["active"] = student_a
            denied_a_v2 = await client.get(f"/api/v1/lessons/{lesson_v2_id}")
            assert denied_a_v2.status_code in {403, 404}
            identities["active"] = student_b
            denied_b_v1 = await client.get(f"/api/v1/lessons/{lesson_v1_id}")
            assert denied_b_v1.status_code in {403, 404}
            identities["active"] = teacher
            public_page = await client.post("/api/v1/courses/search", json={"page": 1, "size": 10})
            assert public_page.status_code == 200, public_page.text
            public_items = public_page.json()["items"]
            assert len(public_items) == 1
            assert public_items[0]["id"] == str(course_id)
            assert public_items[0]["title"] == "v2 program"
            managed = await client.post("/api/v1/courses/my-courses", json={"page": 1, "size": 10})
            assert managed.status_code == 200, managed.text
            identities["active"] = student_a
            courses_a = await client.get("/api/v1/members", params={"page": 1, "size": 10})
            assert courses_a.status_code == 200, courses_a.text
            assert any(
                item["id"] == str(course_id) and item["title"] == "v1 program"
                for item in courses_a.json()["items"]
            )
            identities["active"] = student_b
            courses_b = await client.get("/api/v1/members", params={"page": 1, "size": 10})
            assert courses_b.status_code == 200, courses_b.text
            assert any(
                item["id"] == str(course_id) and item["title"] == "v2 program"
                for item in courses_b.json()["items"]
            )
            identities["active"] = teacher
            teacher_attempts = await client.get(
                f"/api/v1/attempts/courses/{course_id}", params={"page": 1, "size": 10}
            )
            assert teacher_attempts.status_code == 200, teacher_attempts.text
            teacher_attempt_rows = teacher_attempts.json()["items"]
            assert len(teacher_attempt_rows) >= 2
            assert {UUID(item["courseVersionId"]) for item in teacher_attempt_rows} >= {
                v1_id,
                v2_id,
            }
            create_v3 = await client.post(
                f"/api/v1/courses/{course_id}/versions",
                json={
                    "sourceVersionId": str(v1_id),
                    "title": "v3 from archived v1",
                    "description": "third",
                },
            )
            assert create_v3.status_code == 201, create_v3.text
            v3_id = UUID(create_v3.json()["id"])
            assert create_v3.json()["version"] == 3
            async with factory() as verify:
                before_v3_delete = {
                    "A": await _student_sql_snapshot(verify, member_a_id),
                    "B": await _student_sql_snapshot(verify, member_b_id),
                    "versions": tuple(
                        sorted(
                            (row.id, row.status, row.course_settings, row.assignment_settings)
                            for row in (
                                await verify.scalars(
                                    select(CourseVersionOrm).where(
                                        CourseVersionOrm.id.in_([v1_id, v2_id])
                                    )
                                )
                            ).all()
                        )
                    ),
                    "modules": tuple(
                        sorted(
                            (row.id, row.course_version_id, row.title, row.rank)
                            for row in (
                                await verify.scalars(
                                    select(ModuleOrm).where(
                                        ModuleOrm.course_version_id.in_([v1_id, v2_id])
                                    )
                                )
                            ).all()
                        )
                    ),
                    "lessons": tuple(
                        sorted(
                            (row.id, row.module_id, row.title, row.rank, row.content_blocks)
                            for row in (
                                await verify.scalars(
                                    select(LessonOrm)
                                    .join(ModuleOrm)
                                    .where(ModuleOrm.course_version_id.in_([v1_id, v2_id]))
                                )
                            ).all()
                        )
                    ),
                }
            delete_v3 = await client.delete(f"/api/v1/courses/{course_id}/versions/{v3_id}")
            assert delete_v3.status_code == 204, delete_v3.text
            async with factory() as verify:
                course_after_v3 = await verify.get(CourseOrm, course_id)
                v1_after_v3 = await verify.get(CourseVersionOrm, v1_id)
                v2_after_v3 = await verify.get(CourseVersionOrm, v2_id)
                v3_after_v3 = await verify.get(CourseVersionOrm, v3_id)
                member_after_v3 = await verify.get(_enrollment_models.MemberOrm, member_a_id)
                after_v3_delete = {
                    "A": await _student_sql_snapshot(verify, member_a_id),
                    "B": await _student_sql_snapshot(verify, member_b_id),
                    "versions": tuple(
                        sorted(
                            (row.id, row.status, row.course_settings, row.assignment_settings)
                            for row in (
                                await verify.scalars(
                                    select(CourseVersionOrm).where(
                                        CourseVersionOrm.id.in_([v1_id, v2_id])
                                    )
                                )
                            ).all()
                        )
                    ),
                    "modules": tuple(
                        sorted(
                            (row.id, row.course_version_id, row.title, row.rank)
                            for row in (
                                await verify.scalars(
                                    select(ModuleOrm).where(
                                        ModuleOrm.course_version_id.in_([v1_id, v2_id])
                                    )
                                )
                            ).all()
                        )
                    ),
                    "lessons": tuple(
                        sorted(
                            (row.id, row.module_id, row.title, row.rank, row.content_blocks)
                            for row in (
                                await verify.scalars(
                                    select(LessonOrm)
                                    .join(ModuleOrm)
                                    .where(ModuleOrm.course_version_id.in_([v1_id, v2_id]))
                                )
                            ).all()
                        )
                    ),
                }
                assert after_v3_delete == before_v3_delete
                assert course_after_v3 and course_after_v3.published_version_id == v2_id
                assert v1_after_v3 and v1_after_v3.status == "archived"
                assert v2_after_v3 and v2_after_v3.status == "published"
                assert v3_after_v3 and v3_after_v3.deleted_at is not None
                assert member_after_v3 and member_after_v3.course_version_id == v1_id
                attempts_preserved = list(
                    (
                        await verify.scalars(
                            select(AssignmentAttemptOrm).where(
                                AssignmentAttemptOrm.member_id == member_a_id
                            )
                        )
                    ).all()
                )
                evaluations_preserved = list(
                    (
                        await verify.scalars(
                            select(AssignmentEvaluationOrm).where(
                                AssignmentEvaluationOrm.attempt_id == unfinished_attempt_id
                            )
                        )
                    ).all()
                )
                assert len(attempts_preserved) == 4
                assert len(evaluations_preserved) == 1
            create_v4 = await client.post(
                f"/api/v1/courses/{course_id}/versions",
                json={"title": "v4 blank", "description": "fourth"},
            )
            assert create_v4.status_code == 201, create_v4.text
            v4_id = UUID(create_v4.json()["id"])
            assert create_v4.json()["version"] == 4
            async with factory() as verify:
                v4 = await verify.get(CourseVersionOrm, v4_id)
                course_v4 = await verify.get(CourseOrm, course_id)
                assert v4 is not None and v4.status == "draft"
                assert v4.course_settings == {
                    "navigation_policy": "free",
                    "completion_policy": "all_lessons",
                    "mentor_enabled": True,
                }
                assert v4.assignment_settings == {
                    "creation_policy": "teacher_only",
                    "evaluation_policy": "teacher_only",
                    "auto_generate_missing": False,
                    "practice_enabled": True,
                    "tests_enabled": True,
                    "pool_size": 1,
                }
                assert course_v4 is not None and course_v4.published_version_id == v2_id
                assert (course_v4.visibility, course_v4.enrollment_mode) == ("public", "open")
            identities["active"] = student_c
            enroll_c = await client.post(f"/api/v1/members/{course_id}/enroll")
            assert enroll_c.status_code == 201, enroll_c.text
            member_c_id = UUID(enroll_c.json()["id"])
            async with factory() as verify:
                member_c = await verify.get(_enrollment_models.MemberOrm, member_c_id)
                assert member_c is not None and member_c.course_version_id == v2_id
                course_check = await verify.get(CourseOrm, course_id)
                assert course_check is not None and course_check.published_version_id == v2_id
            print(
                "ACCEPTANCE_IDS "
                f"course={course_id} v1={v1_id} v2={v2_id} v3={v3_id} v4={v4_id} "
                f"memberA={member_a_id} memberB={member_b_id} memberC={member_c_id} "
                f"assignmentV1={assignment_v1_id} assignmentV2={assignment_v2_id} "
                f"copiedModule={copied_module_id} attemptA1={unfinished_attempt_id} "
                f"attemptA3={active_attempt_id} attemptA4={attempt_a4_id} attemptB1={attempt_b_id} "
                f"evaluationA={evaluation_id}"
            )
    finally:
        try:
            if created:
                async with engine.begin() as conn:
                    await conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        finally:
            await engine.dispose()


def test_course_versioning_acceptance_single_http_sql_chain() -> None:
    assert DATABASE_URL is not None
    _check_url(DATABASE_URL)
    asyncio.run(asyncio.wait_for(_run(DATABASE_URL), timeout=TIMEOUT * 20))
