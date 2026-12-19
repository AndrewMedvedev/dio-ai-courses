import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from sqlalchemy.dialects import postgresql

from src.courses.domain.assessment.enums import AssignmentType
from src.courses.infra.catalog.database.repos.version import SqlCourseVersionRepository


def test_publish_readiness_checks_active_lesson_requirements_and_assignment_links() -> None:
    async def run() -> None:
        session = SimpleNamespace(scalar=AsyncMock(side_effect=[0] * 8))
        repository = object.__new__(SqlCourseVersionRepository)
        repository._session = session
        version_id = uuid4()

        result = await repository.publish_readiness(
            version_id,
            practice_enabled=True,
            tests_enabled=True,
        )

        assert result == {
            "modules": 0,
            "lessons": 0,
            "empty_modules": 0,
            "draft_assignments": 0,
            "missing_practice": 0,
            "missing_tests": 0,
            "invalid_assignments": 0,
        }
        assert session.scalar.await_count == 7

        statements = [call.args[0] for call in session.scalar.await_args_list]
        compiled = [
            str(statement.compile(dialect=postgresql.dialect())) for statement in statements
        ]
        params = [
            statement.compile(dialect=postgresql.dialect()).params for statement in statements
        ]

        for index, expected_type in (
            (5, AssignmentType.PRACTICE.value),
            (6, AssignmentType.TEST.value),
        ):
            assert "assignments.course_version_id" in compiled[index]
            assert "assignments.unit_type" in compiled[index]
            assert "assignments.unit_id" in compiled[index]
            assert "lessons.id" in compiled[index]
            assert "assignments.status" in compiled[index]
            assert "assignments.deleted_at IS NULL" in compiled[index]
            assert "assignment_versions.deleted_at IS NULL" in compiled[index]
            assert expected_type in params[index].values()

        invalid_sql = compiled[4]
        assert "assignments.unit_id" in invalid_sql
        assert "course_versions.course_id = assignments.unit_id" in invalid_sql
        assert "modules.course_version_id" in invalid_sql
        assert "lessons.deleted_at IS NULL" in invalid_sql
        assert "modules.deleted_at IS NULL" in invalid_sql
        assert "assignments.unit_type NOT IN" in invalid_sql

    asyncio.run(run())


def test_publish_readiness_requires_a_startable_latest_assignment_version() -> None:
    async def run() -> None:
        session = SimpleNamespace(scalar=AsyncMock(side_effect=[0] * 7))
        repository = object.__new__(SqlCourseVersionRepository)
        repository._session = session

        await repository.publish_readiness(
            uuid4(),
            practice_enabled=True,
            tests_enabled=False,
        )

        query = session.scalar.await_args_list[5].args[0]
        compiled = str(query.compile(dialect=postgresql.dialect()))
        assert "assignment_versions.rules" in compiled
        params = query.compile(dialect=postgresql.dialect()).params
        assert {"max_attempts", "due_at"}.issubset(set(params.values()))
        assert "assignment_versions.version" in compiled

    asyncio.run(run())


def test_publish_readiness_skips_disabled_assignment_requirement() -> None:
    async def run() -> None:
        session = SimpleNamespace(scalar=AsyncMock(side_effect=[0] * 6))
        repository = object.__new__(SqlCourseVersionRepository)
        repository._session = session

        await repository.publish_readiness(
            uuid4(),
            practice_enabled=False,
            tests_enabled=True,
        )

        # 4 structural gates + invalid links + required tests; practice is not queried.
        assert session.scalar.await_count == 6
        test_query = session.scalar.await_args_list[5].args[0]
        assert "assignments.type" in str(test_query.compile(dialect=postgresql.dialect()))
        assert (
            AssignmentType.TEST.value
            in test_query.compile(dialect=postgresql.dialect()).params.values()
        )

    asyncio.run(run())
