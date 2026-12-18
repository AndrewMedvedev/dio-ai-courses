"""Opt-in PostgreSQL redelivery test for a real pinned attempt and evaluation."""

from __future__ import annotations

from typing import Any

import asyncio
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from ddf.infra.database.sqlalchemy.base import Base
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.courses.domain.assessment.enums import (
    AssignmentSource,
    AssignmentStatus,
    AssignmentType,
    AttemptStatus,
    EvaluationResult,
    EvaluationStatus,
    ExaminerType,
    UnitType,
)
from src.courses.domain.assessment.events import AttemptSubmitted
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.domain.enrollment.entities import Member
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.infra.assessment.database.models import (
    AssignmentAttemptOrm,
    AssignmentEvaluationOrm,
    AssignmentOrm,
    AssignmentVersionOrm,
)
from src.courses.infra.assessment.database.repos.assignment import SqlAssignmentRepository
from src.courses.infra.assessment.database.repos.attempt import SqlAssignmentAttemptRepository
from src.courses.infra.assessment.database.repos.evaluation import (
    SqlAssignmentEvaluationRepository,
)
from src.courses.infra.assessment.database.repos.version import SqlAssignmentVersionRepository
from src.courses.infra.catalog.database.models import CourseOrm, CourseVersionOrm
from src.courses.infra.enrollment.database.models import MemberOrm

DATABASE_URL = os.environ.get("COURSE_VERSIONING_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set COURSE_VERSIONING_TEST_DATABASE_URL to an explicitly isolated PostgreSQL *_test database",
)


def _load_handler_with_mocked_external_effects():
    """Import the real subscriber while replacing broker and evaluator modules."""
    source_root = Path(__file__).resolve().parents[3] / "src"
    for name, relative in (
        ("src.courses.api", "courses/api"),
        ("src.courses.api.dependencies", "courses/api/dependencies"),
        ("src.courses.api.dependencies.assessment", "courses/api/dependencies/assessment"),
        ("src.courses.api.assessment", "courses/api/assessment"),
        ("src.courses.api.assessment.v1", "courses/api/assessment/v1"),
    ):
        if name not in sys.modules:
            package = ModuleType(name)
            package.__path__ = [str(source_root / relative)]
            package.__package__ = name
            sys.modules[name] = package

    if "src.core" not in sys.modules:
        core_package = ModuleType("src.core")
        core_package.__path__ = [str(source_root / "core")]
        core_package.__package__ = "src.core"
        sys.modules[core_package.__name__] = core_package
    broker_stub = ModuleType("src.core.rabbit")
    broker_stub.broker = SimpleNamespace(publish=AsyncMock())
    broker_stub.events_exchange = object()
    broker_stub.router = SimpleNamespace(subscriber=lambda **kwargs: lambda fn: fn)
    sys.modules[broker_stub.__name__] = broker_stub

    evaluator_stub = ModuleType("src.courses.ai.external_agents.assignmenter")
    evaluator_stub.evaluate = AsyncMock(
        return_value=SimpleNamespace(
            result=EvaluationResult.PASSED,
            score=9.0,
            feedback="mocked evaluation",
        )
    )
    for name in ("src.courses.ai", "src.courses.ai.external_agents"):
        package = ModuleType(name)
        package.__path__ = []
        sys.modules[name] = package
    sys.modules[evaluator_stub.__name__] = evaluator_stub

    repos = ModuleType("src.courses.api.dependencies.repos")
    for alias in (
        "AssignmentRepoDep",
        "AttemptRepoDep",
        "CourseRepoDep",
        "CourseVersionRepoDep",
        "EvaluationRepoDep",
        "MemberRepoDep",
        "VersionRepoDep",
    ):
        setattr(repos, alias, Any)
    sys.modules[repos.__name__] = repos

    evaluation_helpers = ModuleType("src.courses.api.dependencies.assessment.evaluation")
    evaluation_helpers.register_lesson_progress_update = AsyncMock()
    sys.modules[evaluation_helpers.__name__] = evaluation_helpers

    shared_dependencies = ModuleType("src.shared.dependencies")
    shared_dependencies.__path__ = []
    shared_dependencies.DBSession = Any
    sys.modules[shared_dependencies.__name__] = shared_dependencies
    shared = ModuleType("src.shared.dependencies.database")
    shared.EventDispatcherDep = Any
    sys.modules[shared.__name__] = shared

    from src.courses.api.assessment.v1.broker import on_attempt_submitted

    return on_attempt_submitted, broker_stub.broker, evaluator_stub.evaluate


HANDLER, MOCKED_BROKER, MOCKED_EVALUATE = _load_handler_with_mocked_external_effects()


async def _run(database_url: str) -> None:
    url = make_url(database_url)
    if not url.database or not url.database.endswith("_test"):
        raise AssertionError("Refusing database URL unless the database name ends with _test")
    if not url.drivername.startswith("postgresql+"):
        raise AssertionError("COURSE_VERSIONING_TEST_DATABASE_URL must use async PostgreSQL")

    MOCKED_BROKER.publish.reset_mock()
    MOCKED_EVALUATE.reset_mock(side_effect=True, return_value=True)
    MOCKED_EVALUATE.return_value = SimpleNamespace(
        result=EvaluationResult.PASSED,
        score=9.0,
        feedback="mocked evaluation",
    )
    schema = f"attempt_events_{uuid4().hex}"
    engine = create_async_engine(database_url)
    isolated_engine = engine.execution_options(schema_translate_map={None: schema})
    tables = [
        CourseOrm.__table__,
        CourseVersionOrm.__table__,
        MemberOrm.__table__,
        AssignmentOrm.__table__,
        AssignmentVersionOrm.__table__,
        AssignmentAttemptOrm.__table__,
        AssignmentEvaluationOrm.__table__,
    ]
    created = False

    async def cleanup() -> None:
        try:
            if created:
                async with engine.begin() as connection:
                    await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        finally:
            await engine.dispose()

    try:
        async with engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        created = True
        async with isolated_engine.begin() as connection:
            await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))

        now = datetime.now(UTC)
        course_id, program_id, member_id = uuid4(), uuid4(), uuid4()
        assignment_id, assignment_version_id, attempt_id = uuid4(), uuid4(), uuid4()
        user_id, organization_id = uuid4(), uuid4()
        async with async_sessionmaker(isolated_engine, expire_on_commit=False)() as session:
            session.add(
                CourseOrm(
                    id=course_id,
                    created_at=now,
                    updated_at=now,
                    creator_id=uuid4(),
                    organization_id=organization_id,
                    visibility="private",
                    enrollment_mode="open",
                )
            )
            await session.flush()
            session.add(
                CourseVersionOrm(
                    id=program_id,
                    created_at=now,
                    updated_at=now,
                    course_id=course_id,
                    version=1,
                    title="Archived pinned v1",
                    description="",
                    difficulty="beginner",
                    tags=[],
                    image_url=None,
                    learning_objectives=[],
                    course_settings={},
                    assignment_settings={"evaluation_policy": "ai_only"},
                    status=CourseVersionStatus.ARCHIVED.value,
                    changelog=None,
                    published_at=now,
                )
            )
            await session.flush()
            session.add_all(
                [
                    MemberOrm(
                        id=member_id,
                        created_at=now,
                        updated_at=now,
                        course_id=course_id,
                        course_version_id=program_id,
                        user_id=user_id,
                        role=MemberRole.STUDENT.value,
                    ),
                    AssignmentOrm(
                        id=assignment_id,
                        created_at=now,
                        updated_at=now,
                        course_version_id=program_id,
                        type=AssignmentType.PRACTICE.value,
                        source=AssignmentSource.TEACHER.value,
                        status=AssignmentStatus.PUBLISHED.value,
                        unit_type=UnitType.COURSE.value,
                        unit_id=course_id,
                    ),
                ]
            )
            await session.flush()
            session.add(
                AssignmentVersionOrm(
                    id=assignment_version_id,
                    created_at=now,
                    updated_at=now,
                    assignment_id=assignment_id,
                    version=1,
                    title="Original v1 assignment revision",
                    description="",
                    content={
                        "type": "practice",
                        "instructions": "Solve",
                        "tasks": ["Task"],
                        "evaluation_criteria": [],
                        "submission_instructions": "Upload",
                    },
                    rules={"required": True, "max_score": 10, "min_score": 0},
                )
            )
            await session.flush()
            session.add(
                AssignmentAttemptOrm(
                    id=attempt_id,
                    created_at=now,
                    updated_at=now,
                    assignment_id=assignment_id,
                    version_id=assignment_version_id,
                    member_id=member_id,
                    attempt=1,
                    status=AttemptStatus.SUBMITTED.value,
                    answers={"type": "practice", "stored_object_id": str(uuid4())},
                    expires_at=None,
                )
            )
            await session.commit()

        pinned_member = Member(
            id=member_id,
            created_at=now,
            updated_at=now,
            role=MemberRole.STUDENT,
            course_id=course_id,
            user_id=user_id,
            course_version_id=program_id,
        )
        async with async_sessionmaker(isolated_engine, expire_on_commit=False)() as session:
            attempt_repo = SqlAssignmentAttemptRepository(session)
            assignment_repo = SqlAssignmentRepository(session)
            version_repo = SqlAssignmentVersionRepository(session)
            evaluation_repo = SqlAssignmentEvaluationRepository(session)

            class MemberRepo:
                async def read(self, _member_id):
                    return pinned_member

            class ProgramRepo:
                async def read(self, _program_id):
                    return SimpleNamespace(id=program_id, course_id=course_id)

            class CourseRepo:
                async def read_assignment_settings_for_version(self, _program_id):
                    return SimpleNamespace(evaluation_policy="ai_only")

            class Transaction:
                async def __call__(self, _evaluation):
                    await session.commit()

            event = AttemptSubmitted(
                attempt_id=attempt_id,
                assignment_id=assignment_id,
                version_id=assignment_version_id,
                member_id=member_id,
            )
            kwargs = {
                "event": event,
                "attempt_repo": attempt_repo,
                "version_repo": version_repo,
                "evaluation_repo": evaluation_repo,
                "member_repo": MemberRepo(),
                "course_repo": CourseRepo(),
                "program_repo": ProgramRepo(),
                "transaction": Transaction(),
                "assignment_repo": assignment_repo,
                "session": session,
            }
            await HANDLER(**kwargs)
            await HANDLER(**kwargs)
            assert MOCKED_EVALUATE.await_count == 1

        async with async_sessionmaker(isolated_engine, expire_on_commit=False)() as session:
            result_count = await session.scalar(
                select(func.count())
                .select_from(AssignmentEvaluationOrm)
                .where(
                    AssignmentEvaluationOrm.attempt_id == attempt_id,
                    AssignmentEvaluationOrm.examiner_type == ExaminerType.AI.value,
                    AssignmentEvaluationOrm.deleted_at.is_(None),
                )
            )
            assert result_count == 1
    finally:
        task = asyncio.create_task(cleanup())
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            await task
            raise


def test_redelivered_event_creates_one_evaluation_on_isolated_postgresql() -> None:
    assert DATABASE_URL is not None
    asyncio.run(_run(DATABASE_URL))
