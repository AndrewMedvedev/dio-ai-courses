"""Opt-in PostgreSQL tests for CourseVersion settings PATCH serialization."""

from __future__ import annotations

from typing import Any, cast

import asyncio
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from ddf.infra.database.sqlalchemy.base import Base
from pydantic import ValidationError
from sqlalchemy import select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.courses.application.catalog.dtos.version import UpdateCourseVersionDTO
from src.courses.application.catalog.services.versioning import CourseVersioningService
from src.courses.infra.catalog.database.models import CourseOrm, CourseVersionOrm
from src.courses.infra.catalog.database.repos.course import SqlCourseRepository
from src.courses.infra.catalog.database.repos.version import SqlCourseVersionRepository

DATABASE_URL = os.environ.get("COURSE_VERSIONING_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason=(
        "Set COURSE_VERSIONING_TEST_DATABASE_URL to an explicitly isolated PostgreSQL test database"
    ),
)
_TIMEOUT = 10


def _repositories(session) -> tuple[Any, Any]:
    course_repo = object.__new__(SqlCourseRepository)
    course_repo._session = session
    version_repo = object.__new__(SqlCourseVersionRepository)
    version_repo._session = session
    return course_repo, version_repo


async def _patch(session, course_id, version_id, **settings):
    course_repo, version_repo = _repositories(session)
    await CourseVersioningService(course_repo, version_repo, session).update_draft(
        course_id,
        version_id,
        UpdateCourseVersionDTO(assignment_settings=settings),
    )


async def _patch_from_factory(factory, course_id, version_id, **settings):
    async with factory() as session:
        await _patch(session, course_id, version_id, **settings)


async def _run(database_url: str) -> None:
    url = make_url(database_url)
    if (
        url.drivername != "postgresql+asyncpg"
        or url.host != "localhost"
        or url.port != 5433
        or url.database != "course_versioning_test"
        or url.username != "user"
    ):
        raise AssertionError("Refusing PostgreSQL URL outside the exact approved test target")

    schema = f"course_settings_{uuid4().hex}"
    engine = create_async_engine(database_url)
    isolated_engine = engine.execution_options(schema_translate_map={None: schema})
    created = False
    tables = [CourseOrm.__table__, CourseVersionOrm.__table__]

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
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(sync, tables=cast(Any, tables))
            )

        factory = async_sessionmaker(isolated_engine, expire_on_commit=False)
        course_id, version_id = uuid4(), uuid4()
        now = datetime.now(UTC)
        async with factory() as setup:
            setup.add(
                CourseOrm(
                    id=course_id,
                    creator_id=uuid4(),
                    organization_id=uuid4(),
                    visibility="private",
                    enrollment_mode="open",
                )
            )
            setup.add(
                CourseVersionOrm(
                    id=version_id,
                    course_id=course_id,
                    version=1,
                    title="v1",
                    description="draft",
                    difficulty="beginner",
                    tags=[],
                    image_url=None,
                    learning_objectives=[],
                    course_settings={
                        "navigation_policy": "free",
                        "completion_policy": "all_lessons",
                        "mentor_enabled": True,
                    },
                    assignment_settings={
                        "creation_policy": "teacher_only",
                        "evaluation_policy": "teacher_only",
                        "auto_generate_missing": False,
                        "practice_enabled": True,
                        "tests_enabled": True,
                        "pool_size": 1,
                    },
                    status="draft",
                    changelog=None,
                    published_at=None,
                    created_at=now,
                    updated_at=now,
                )
            )
            await setup.commit()

        async with factory() as verify:
            with pytest.raises(ValidationError):
                await _patch(
                    verify,
                    course_id,
                    version_id,
                    practiceEnabled=False,
                    poolSize=True,
                )
            stored = await verify.get(CourseVersionOrm, version_id)
            assert stored is not None
            assert stored.assignment_settings["practice_enabled"] is True
            assert stored.assignment_settings["pool_size"] == 1

        async def run_queued_pair(
            first_patch: dict, second_patch: dict, *, cancel_waiter: bool = False
        ) -> None:
            first_merged = asyncio.Event()
            release_first = asyncio.Event()
            async with factory() as first, factory() as second:
                first_course_repo, first_repo = _repositories(first)
                second_course_repo, second_repo = _repositories(second)
                holder_pid = int(await first.scalar(text("SELECT pg_backend_pid()")))
                waiter_pid = int(await second.scalar(text("SELECT pg_backend_pid()")))
                original_update = first_repo.update

                async def pause_before_first_write(version):
                    first_merged.set()
                    await asyncio.wait_for(release_first.wait(), timeout=_TIMEOUT)
                    await original_update(version)

                first_repo.update = pause_before_first_write

                async def operation(session, course_repo, version_repo, patch):
                    await CourseVersioningService(course_repo, version_repo, session).update_draft(
                        course_id,
                        version_id,
                        UpdateCourseVersionDTO(assignment_settings=patch),
                    )

                first_task = asyncio.create_task(
                    operation(first, first_course_repo, first_repo, first_patch)
                )
                second_task = None
                try:
                    await asyncio.wait_for(first_merged.wait(), timeout=_TIMEOUT)
                    second_task = asyncio.create_task(
                        operation(second, second_course_repo, second_repo, second_patch)
                    )

                    async def is_blocked() -> bool:
                        async with factory() as observer:
                            return (
                                await observer.scalar(
                                    text("SELECT :holder = ANY(pg_blocking_pids(:waiter))"),
                                    {"holder": holder_pid, "waiter": waiter_pid},
                                )
                                is True
                            )

                    async def wait_for_block() -> None:
                        while not await is_blocked():
                            await asyncio.sleep(0.01)

                    await asyncio.wait_for(wait_for_block(), timeout=_TIMEOUT)
                    if cancel_waiter:
                        second_task.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await asyncio.wait_for(second_task, timeout=_TIMEOUT)
                        second_task = None
                    release_first.set()
                    await asyncio.wait_for(first_task, timeout=_TIMEOUT)
                    if second_task is not None:
                        await asyncio.wait_for(second_task, timeout=_TIMEOUT)
                finally:
                    release_first.set()
                    for task in (first_task, second_task):
                        if task is not None and not task.done():
                            task.cancel()
                    await asyncio.wait_for(
                        asyncio.gather(
                            *(task for task in (first_task, second_task) if task is not None),
                            return_exceptions=True,
                        ),
                        timeout=_TIMEOUT,
                    )

        untouched_settings = {
            "creation_policy": "teacher_only",
            "evaluation_policy": "teacher_only",
            "auto_generate_missing": False,
            "tests_enabled": True,
        }

        async def assert_settings(*, pool_size: int, practice_enabled: bool) -> None:
            async with factory() as verify:
                stored = await verify.get(CourseVersionOrm, version_id)
                assert stored is not None
                assert stored.assignment_settings == {
                    **untouched_settings,
                    "practice_enabled": practice_enabled,
                    "pool_size": pool_size,
                }

        # Different fields, both serializations: inspect each committed outcome
        # before starting the next race.
        await run_queued_pair({"poolSize": 4}, {"practiceEnabled": False})
        await assert_settings(pool_size=4, practice_enabled=False)
        await run_queued_pair({"practiceEnabled": True}, {"poolSize": 8})
        await assert_settings(pool_size=8, practice_enabled=True)

        # Same field, both serialization orders: the last committed PATCH wins.
        await run_queued_pair({"poolSize": 10}, {"poolSize": 11})
        await assert_settings(pool_size=11, practice_enabled=True)
        await run_queued_pair({"poolSize": 13}, {"poolSize": 12})
        await assert_settings(pool_size=12, practice_enabled=True)

        # A waiting request is canceled only after PostgreSQL proves the exact PID
        # is blocked by the holder; the holder commits and a fresh retry succeeds.
        await run_queued_pair({"poolSize": 14}, {"poolSize": 15}, cancel_waiter=True)
        await assert_settings(pool_size=14, practice_enabled=True)
        await _patch_from_factory(factory, course_id, version_id, poolSize=16)
        await assert_settings(pool_size=16, practice_enabled=True)

        # Inject failure only after the actual SQL UPDATE has executed, before commit.
        async with factory() as failing:
            course_repo, version_repo = _repositories(failing)
            real_update = version_repo.update

            async def update_then_fail(version):
                await real_update(version)
                await failing.flush()
                persisted_value = await failing.scalar(
                    select(CourseVersionOrm.assignment_settings).where(
                        CourseVersionOrm.id == version_id
                    )
                )
                assert persisted_value is not None
                assert persisted_value["pool_size"] == 17
                raise RuntimeError("fail after SQL UPDATE")

            version_repo.update = update_then_fail
            with pytest.raises(RuntimeError, match="fail after SQL UPDATE"):
                await CourseVersioningService(course_repo, version_repo, failing).update_draft(
                    course_id,
                    version_id,
                    UpdateCourseVersionDTO(assignment_settings={"poolSize": 17}),
                )
            assert not failing.in_transaction()
        async with factory() as verify:
            stored = await verify.get(CourseVersionOrm, version_id)
            assert stored is not None
            assert stored.assignment_settings["pool_size"] == 16
            assert stored.assignment_settings["practice_enabled"] is True
        await _patch_from_factory(factory, course_id, version_id, poolSize=18)
        await assert_settings(pool_size=18, practice_enabled=True)

        # Session A has a stale ORM object in its identity map. Session B commits first;
        # A's locking repository query must refresh it before the settings merge.
        async with factory() as first, factory() as second:
            stale = await first.scalar(
                select(CourseVersionOrm).where(CourseVersionOrm.id == version_id)
            )
            assert stale is not None
            assert stale.assignment_settings["tests_enabled"] is True
            await _patch(second, course_id, version_id, testsEnabled=False)
            await first.scalar(select(CourseOrm).where(CourseOrm.id == course_id))
            await _patch(first, course_id, version_id, poolSize=7)
        async with factory() as verify:
            stored = await verify.get(CourseVersionOrm, version_id)
            assert stored is not None
            assert stored.assignment_settings["tests_enabled"] is False
            assert stored.assignment_settings["pool_size"] == 7
    finally:
        cleanup_task = asyncio.create_task(cleanup())
        try:
            await asyncio.wait_for(asyncio.shield(cleanup_task), timeout=_TIMEOUT)
        except asyncio.CancelledError:
            await cleanup_task
            raise


def test_postgresql_settings_patches_are_serialized_across_sessions() -> None:
    assert DATABASE_URL is not None
    asyncio.run(asyncio.wait_for(_run(DATABASE_URL), timeout=60))
