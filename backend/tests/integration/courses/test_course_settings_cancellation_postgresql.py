"""PostgreSQL cancellation checks for course availability and archive handlers."""

from __future__ import annotations

import asyncio
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from uuid import uuid4

import pytest
from ddf.infra.database.sqlalchemy.base import Base
from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

_SOURCE_ROOT = Path(__file__).resolve().parents[3] / "src"
if "src" not in sys.modules:
    source_package = ModuleType("src")
    source_package.__path__ = [str(_SOURCE_ROOT)]
    source_package.__package__ = "src"
    sys.modules["src"] = source_package
from course_versioning_test_imports import install_course_test_di_stubs

install_course_test_di_stubs()
for package_name, package_path in (
    ("src.courses.api.catalog", "courses/api/catalog"),
    ("src.courses.api.catalog.v1", "courses/api/catalog/v1"),
):
    package = ModuleType(package_name)
    package.__path__ = [str(_SOURCE_ROOT / package_path)]
    package.__package__ = package_name
    sys.modules[package_name] = package
sys.modules["src.courses.api.dependencies.repos"].get_course_repo = lambda: None
iam_dependencies = sys.modules.get("src.iam.dependencies")
if iam_dependencies is None:
    iam_dependencies = ModuleType("src.iam.dependencies")
    sys.modules["src.iam.dependencies"] = iam_dependencies
iam_dependencies.require_permissions = lambda *args, **kwargs: lambda: None
identity_module = ModuleType("src.iam.dependencies.identity")
identity_module.CurrentIdentity = object
sys.modules["src.iam.dependencies.identity"] = identity_module
from src.courses.api.catalog.v1.course import archive_course, update_course_settings
from src.courses.application.catalog.dtos.settings import CourseAvailabilityUpdateDTO
from src.courses.domain.catalog.enums import CourseEnrollmentMode, CourseVisibility
from src.courses.infra.catalog.database.models import CourseOrm, CourseVersionOrm
from src.courses.infra.catalog.database.repos.course import SqlCourseRepository

DATABASE_URL = os.environ.get("COURSE_VERSIONING_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set COURSE_VERSIONING_TEST_DATABASE_URL to the explicitly isolated PostgreSQL target",
)
APPROVED = ("postgresql+asyncpg", "localhost", 5433, "course_versioning_test", "user")


def _check_url(value: str) -> None:
    url = make_url(value)
    if (url.drivername, url.host, url.port, url.database, url.username) != APPROVED:
        raise AssertionError("Refusing PostgreSQL URL outside the exact approved test target")


async def _run(database_url: str) -> None:
    _check_url(database_url)
    schema = f"course_cancel_{uuid4().hex}"
    engine = create_async_engine(database_url)
    isolated = engine.execution_options(schema_translate_map={None: schema})
    created = False
    try:
        async with engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        created = True
        async with isolated.begin() as connection:
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(
                    sync, tables=[CourseOrm.__table__, CourseVersionOrm.__table__]
                )
            )
        factory = async_sessionmaker(isolated, expire_on_commit=False)
        ids = [uuid4(), uuid4()]
        async with factory() as setup:
            setup.add_all(
                CourseOrm(
                    id=ident,
                    creator_id=uuid4(),
                    organization_id=uuid4(),
                    visibility="private",
                    enrollment_mode="invite_only",
                )
                for ident in ids
            )
            await setup.commit()

        async def canceled_after_update(ident, operation):
            async with factory() as session:
                repo = SqlCourseRepository(session)
                original_update = repo.update
                updated = asyncio.Event()

                async def update_then_cancel(course):
                    await original_update(course)
                    await session.flush()
                    row = await session.scalar(
                        select(CourseOrm)
                        .where(CourseOrm.id == ident)
                        .execution_options(populate_existing=True)
                    )
                    assert row is not None
                    if operation == "availability":
                        assert (row.visibility, row.enrollment_mode) == ("public", "open")
                    else:
                        assert row.archived_at is not None
                    updated.set()
                    raise asyncio.CancelledError

                repo.update = update_then_cancel
                with pytest.raises(asyncio.CancelledError):
                    if operation == "availability":
                        await update_course_settings(
                            ident,
                            CourseAvailabilityUpdateDTO(
                                visibility="public", enrollment_mode="open"
                            ),
                            repo,
                            session,
                        )
                    else:
                        await archive_course(ident, repo, session)
                assert updated.is_set()
                assert not session.in_transaction()

            async with factory() as observer:
                row = await observer.get(CourseOrm, ident)
                assert row is not None
                if operation == "availability":
                    assert (row.visibility, row.enrollment_mode) == ("private", "invite_only")
                else:
                    assert row.archived_at is None

            # A separate transaction must immediately acquire the row lock and retry.
            async with factory() as retry:
                row = await SqlCourseRepository(retry).lock_for_update(ident)
                assert row is not None
                if operation == "availability":
                    row.change_visibility(CourseVisibility.PUBLIC)
                    row.change_enrollment_mode(CourseEnrollmentMode.OPEN)
                    await SqlCourseRepository(retry).update(row)
                else:
                    row.archive(datetime.now(UTC))
                    await SqlCourseRepository(retry).update(row)
                await retry.commit()
            async with factory() as verify:
                row = await verify.get(CourseOrm, ident)
                assert row is not None
                if operation == "availability":
                    assert (row.visibility, row.enrollment_mode) == ("public", "open")
                else:
                    assert row.archived_at is not None

        await canceled_after_update(ids[0], "availability")
        await canceled_after_update(ids[1], "archive")
    finally:
        try:
            if created:
                async with engine.begin() as connection:
                    await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        finally:
            await engine.dispose()


def test_course_availability_and_archive_cancellation_rollback_on_postgresql() -> None:
    assert DATABASE_URL is not None
    asyncio.run(asyncio.wait_for(_run(DATABASE_URL), timeout=60))
