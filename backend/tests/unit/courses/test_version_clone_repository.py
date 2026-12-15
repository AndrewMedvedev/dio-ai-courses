import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from src.courses.domain.assessment.enums import AssignmentStatus
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.infra.catalog.database.models import CourseVersionOrm
from src.courses.infra.catalog.database.repos.version import SqlCourseVersionRepository


@pytest.mark.parametrize(
    "source_status",
    [CourseVersionStatus.PUBLISHED.value, CourseVersionStatus.ARCHIVED.value],
)
def test_program_clone_selects_only_published_assignments(source_status: str) -> None:
    async def run() -> None:
        session = SimpleNamespace(
            scalar=AsyncMock(return_value=source_status),
            scalars=AsyncMock(return_value=SimpleNamespace(all=list)),
            add=AsyncMock(),
        )
        repository = object.__new__(SqlCourseVersionRepository)
        repository._session = session

        await repository.clone_structure(
            uuid4(),
            uuid4(),
            copy_modules=False,
            copy_lessons=False,
            copy_content=False,
            copy_assignments=True,
        )

        statement = session.scalars.await_args.args[0]
        compiled = statement.compile(dialect=postgresql.dialect())
        assert "assignments.status IN" in str(compiled)
        assert [AssignmentStatus.PUBLISHED.value] in compiled.params.values()
        assert "assignments.deleted_at IS NULL" in str(compiled)

    asyncio.run(run())


def test_next_version_number_uses_max_including_soft_deleted_rows() -> None:
    async def run() -> None:
        session = SimpleNamespace(scalar=AsyncMock(return_value=3))
        repository = object.__new__(SqlCourseVersionRepository)
        repository._session = session

        assert await repository.next_number(uuid4()) == 4
        statement = session.scalar.await_args.args[0]
        compiled = statement.compile(dialect=postgresql.dialect())
        assert "course_versions.version" in str(compiled)
        assert "course_versions.deleted_at" not in str(compiled)

    asyncio.run(run())


def test_program_clone_rejects_draft_source_before_reading_assignments() -> None:
    async def run() -> None:
        session = SimpleNamespace(
            scalar=AsyncMock(return_value=CourseVersionStatus.DRAFT.value),
            scalars=AsyncMock(),
        )
        repository = object.__new__(SqlCourseVersionRepository)
        repository._session = session

        with pytest.raises(ValueError, match="Only published or archived"):
            await repository.clone_structure(
                uuid4(),
                uuid4(),
                copy_modules=False,
                copy_lessons=False,
                copy_content=False,
                copy_assignments=True,
            )

        session.scalars.assert_not_awaited()

    asyncio.run(run())
