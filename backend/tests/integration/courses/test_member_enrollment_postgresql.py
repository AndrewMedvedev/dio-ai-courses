"""Opt-in concurrent enrollment check on an isolated PostgreSQL schema."""

import asyncio
import os
from uuid import uuid4

import pytest
from course_versioning_test_imports import install_course_test_di_stubs
from ddf.infra.database.sqlalchemy.base import Base
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

install_course_test_di_stubs()

from src.courses.api.dependencies.enrollment.member import sign_course
from src.courses.infra.catalog.database.models import CourseOrm, CourseVersionOrm
from src.courses.infra.catalog.database.repos.course import SqlCourseRepository
from src.courses.infra.catalog.database.repos.version import SqlCourseVersionRepository
from src.courses.infra.enrollment.database.models import MemberOrm
from src.courses.infra.enrollment.database.repos.member import SqlMemberRepository
from src.iam.application.dtos import Identity, IdentityType

DATABASE_URL = os.environ.get("COURSE_VERSIONING_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set COURSE_VERSIONING_TEST_DATABASE_URL to an explicitly isolated PostgreSQL test database",
)


def test_two_concurrent_enrollments_create_one_current_binding() -> None:
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")

    async def run() -> None:
        url = make_url(DATABASE_URL)
        if (
            url.drivername != "postgresql+asyncpg"
            or url.host != "localhost"
            or url.port != 5433
            or url.database != "course_versioning_test"
            or url.username != "user"
        ):
            raise AssertionError("Refusing PostgreSQL URL outside the exact approved test target")

        schema = f"course_enrollment_{uuid4().hex}"
        engine = create_async_engine(DATABASE_URL)
        isolated = engine.execution_options(schema_translate_map={None: schema})
        created = False
        try:
            async with engine.begin() as connection:
                await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
            created = True
            async with isolated.begin() as connection:
                await connection.run_sync(
                    lambda sync: Base.metadata.create_all(
                        sync,
                        tables=[
                            CourseOrm.__table__,
                            CourseVersionOrm.__table__,
                            MemberOrm.__table__,
                        ],
                    )
                )

            factory = async_sessionmaker(isolated, expire_on_commit=False)
            course_id, version_id, user_id, organization_id = (
                uuid4(),
                uuid4(),
                uuid4(),
                uuid4(),
            )
            async with factory() as session:
                session.add(
                    CourseOrm(
                        id=course_id,
                        creator_id=uuid4(),
                        organization_id=organization_id,
                        visibility="public",
                        enrollment_mode="open",
                        published_version_id=None,
                    )
                )
                session.add(
                    CourseVersionOrm(
                        id=version_id,
                        course_id=course_id,
                        version=1,
                        title="Published",
                        description="",
                        difficulty="beginner",
                        tags=[],
                        image_url=None,
                        learning_objectives=[],
                        course_settings={},
                        assignment_settings={},
                        status="published",
                        changelog=None,
                        published_at=None,
                    )
                )
                await session.flush()
                course = await session.get(CourseOrm, course_id)
                assert course is not None
                course.published_version_id = version_id
                await session.commit()

            identity = Identity(
                id=user_id,
                type=IdentityType.USER,
                organization_id=organization_id,
            )
            first_locked = asyncio.Event()
            release_first = asyncio.Event()
            second_lock_started = asyncio.Event()
            first_backend_pid: int | None = None
            second_backend_pid: int | None = None

            class PauseAfterFirstCourseLock:
                def __init__(self, repository, *, pause: bool):
                    self.repository = repository
                    self.pause = pause

                async def lock_for_update(self, locked_course_id):
                    nonlocal first_backend_pid, second_backend_pid
                    if self.pause:
                        first_backend_pid = await self.repository._session.scalar(
                            text("SELECT pg_backend_pid()")
                        )
                    else:
                        second_backend_pid = await self.repository._session.scalar(
                            text("SELECT pg_backend_pid()")
                        )
                        second_lock_started.set()
                    course = await self.repository.lock_for_update(locked_course_id)
                    if self.pause:
                        first_locked.set()
                        await release_first.wait()
                    return course

                def __getattr__(self, name):
                    return getattr(self.repository, name)

            async def enroll(*, pause: bool, enrollment_identity=identity) -> str:
                async with factory() as session:
                    await session.execute(text("SET LOCAL lock_timeout = '4s'"))
                    await session.execute(text("SET LOCAL statement_timeout = '6s'"))
                    try:
                        await sign_course(
                            SqlMemberRepository(session),
                            PauseAfterFirstCourseLock(SqlCourseRepository(session), pause=pause),
                            SqlCourseVersionRepository(session),
                            session,
                            enrollment_identity,
                            course_id,
                        )
                        return "created"
                    except Exception as error:
                        from ddf.application.exceptions import AlreadyExistsError

                        if isinstance(error, AlreadyExistsError):
                            return "already_exists"
                        raise

            first_task = asyncio.create_task(enroll(pause=True))
            try:
                await asyncio.wait_for(first_locked.wait(), timeout=3)
                second_task = asyncio.create_task(enroll(pause=False))
                await asyncio.wait_for(second_lock_started.wait(), timeout=3)
                assert second_backend_pid is not None

                async def second_is_blocked_by_first() -> bool:
                    deadline = asyncio.get_running_loop().time() + 3
                    while asyncio.get_running_loop().time() < deadline:
                        async with isolated.connect() as connection:
                            waiting = await connection.scalar(
                                text("SELECT :holder = ANY(pg_blocking_pids(:waiter))"),
                                {"holder": first_backend_pid, "waiter": second_backend_pid},
                            )
                        if waiting:
                            return True
                        await asyncio.sleep(0.025)
                    return False

                assert first_backend_pid is not None
                assert await second_is_blocked_by_first()
                release_first.set()
                first_result, second_result = await asyncio.wait_for(
                    asyncio.gather(first_task, second_task), timeout=8
                )
            finally:
                release_first.set()
                if not first_task.done():
                    first_task.cancel()
                    await asyncio.gather(first_task, return_exceptions=True)
                if "second_task" in locals() and not second_task.done():
                    second_task.cancel()
                    await asyncio.gather(second_task, return_exceptions=True)
            assert first_result == "created"
            assert second_result == "already_exists"
            assert await asyncio.wait_for(enroll(pause=False), timeout=8) == "already_exists"

            canceled_user_id = uuid4()
            canceled_identity = Identity(
                id=canceled_user_id,
                type=IdentityType.USER,
                organization_id=organization_id,
            )
            holder_locked = asyncio.Event()
            release_holder = asyncio.Event()
            waiting_pid_ready = asyncio.Event()
            holder_pid: int | None = None
            waiter_pid: int | None = None

            class PauseEnrollmentLock:
                def __init__(self, repository, *, pause: bool):
                    self.repository = repository
                    self.pause = pause

                def __getattr__(self, name):
                    return getattr(self.repository, name)

                async def lock_for_update(self, locked_course_id):
                    nonlocal holder_pid, waiter_pid
                    pid = await self.repository._session.scalar(text("SELECT pg_backend_pid()"))
                    if self.pause:
                        holder_pid = pid
                    else:
                        waiter_pid = pid
                        waiting_pid_ready.set()
                    course = await self.repository.lock_for_update(locked_course_id)
                    if self.pause:
                        holder_locked.set()
                        await release_holder.wait()
                    return course

            async def enroll_with_repo_lock(*, pause: bool) -> str:
                async with factory() as session:
                    await session.execute(text("SET LOCAL lock_timeout = '4s'"))
                    await session.execute(text("SET LOCAL statement_timeout = '6s'"))
                    try:
                        await sign_course(
                            SqlMemberRepository(session),
                            PauseEnrollmentLock(SqlCourseRepository(session), pause=pause),
                            SqlCourseVersionRepository(session),
                            session,
                            canceled_identity,
                            course_id,
                        )
                        return "created"
                    except Exception as error:
                        from ddf.application.exceptions import AlreadyExistsError

                        if isinstance(error, AlreadyExistsError):
                            return "already_exists"
                        raise

            holder_task = asyncio.create_task(enroll_with_repo_lock(pause=True))
            try:
                await asyncio.wait_for(holder_locked.wait(), timeout=3)
                waiter_task = asyncio.create_task(enroll_with_repo_lock(pause=False))
                await asyncio.wait_for(waiting_pid_ready.wait(), timeout=3)
                assert holder_pid is not None and waiter_pid is not None

                async def waiter_is_blocked_by_holder() -> bool:
                    deadline = asyncio.get_running_loop().time() + 3
                    while asyncio.get_running_loop().time() < deadline:
                        async with isolated.connect() as connection:
                            blocked = await connection.scalar(
                                text("SELECT :holder = ANY(pg_blocking_pids(:waiter))"),
                                {"holder": holder_pid, "waiter": waiter_pid},
                            )
                        if blocked:
                            return True
                        await asyncio.sleep(0.025)
                    return False

                assert await waiter_is_blocked_by_holder()
                waiter_task.cancel()
                canceled_result = await asyncio.gather(waiter_task, return_exceptions=True)
                assert isinstance(canceled_result[0], asyncio.CancelledError)
                release_holder.set()
                assert await asyncio.wait_for(holder_task, timeout=8) == "created"
            finally:
                release_holder.set()
                if not holder_task.done():
                    holder_task.cancel()
                    await asyncio.gather(holder_task, return_exceptions=True)
                if "waiter_task" in locals() and not waiter_task.done():
                    waiter_task.cancel()
                    await asyncio.gather(waiter_task, return_exceptions=True)
            assert (
                await asyncio.wait_for(enroll_with_repo_lock(pause=False), timeout=8)
                == "already_exists"
            )
            async with factory() as session:
                for expected_user_id in (user_id, canceled_user_id):
                    rows = list(
                        (
                            await session.scalars(
                                select(MemberOrm).where(
                                    MemberOrm.course_id == course_id,
                                    MemberOrm.user_id == expected_user_id,
                                )
                            )
                        ).all()
                    )
                    assert len(rows) == 1
                    member = rows[0]
                    assert member.deleted_at is None
                    assert member.user_id == expected_user_id
                    assert member.course_id == course_id
                    assert member.role == "student"
                    assert member.course_version_id == version_id

            rollback_user_id = uuid4()
            rollback_identity = Identity(
                id=rollback_user_id,
                type=IdentityType.USER,
                organization_id=organization_id,
            )
            inserted = asyncio.Event()

            class FailAfterMemberInsert:
                def __init__(self, repository):
                    self.repository = repository

                def __getattr__(self, name):
                    return getattr(self.repository, name)

                async def create(self, member):
                    await self.repository.create(member)
                    await self.repository._session.flush()
                    inserted.set()
                    raise RuntimeError("injected failure after Member INSERT")

            async with factory() as session:
                with pytest.raises(RuntimeError, match="after Member INSERT"):
                    await asyncio.wait_for(
                        sign_course(
                            FailAfterMemberInsert(SqlMemberRepository(session)),
                            SqlCourseRepository(session),
                            SqlCourseVersionRepository(session),
                            session,
                            rollback_identity,
                            course_id,
                        ),
                        timeout=8,
                    )
                assert inserted.is_set()
                assert not session.in_transaction()
            async with factory() as session:
                assert (
                    await session.scalar(
                        select(func.count())
                        .select_from(MemberOrm)
                        .where(
                            MemberOrm.course_id == course_id,
                            MemberOrm.user_id == rollback_user_id,
                        )
                    )
                    == 0
                )

            async with factory() as session:
                response = await asyncio.wait_for(
                    sign_course(
                        SqlMemberRepository(session),
                        SqlCourseRepository(session),
                        SqlCourseVersionRepository(session),
                        session,
                        rollback_identity,
                        course_id,
                    ),
                    timeout=8,
                )
                assert response.course_id == course_id
                assert response.role.value == "student"
            async with factory() as session:
                retry_rows = list(
                    (
                        await session.scalars(
                            select(MemberOrm).where(
                                MemberOrm.course_id == course_id,
                                MemberOrm.user_id == rollback_user_id,
                            )
                        )
                    ).all()
                )
                assert len(retry_rows) == 1
                member = retry_rows[0]
                assert member.deleted_at is None
                assert member.user_id == rollback_user_id
                assert member.course_id == course_id
                assert member.role == "student"
                assert member.course_version_id == version_id
        finally:
            if created:
                async with engine.begin() as connection:
                    await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            await engine.dispose()

    asyncio.run(run())
