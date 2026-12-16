"""Deterministic PostgreSQL races for course draft creation and publication."""

from typing import Any, cast

import asyncio
import os
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from course_versioning_test_imports import install_course_test_di_stubs
from ddf.application.events import EventDispatcher
from ddf.application.exceptions import NotFoundError
from ddf.domain.exceptions import InvalidStateError
from ddf.domain.vo import Email
from ddf.infra.database.sqlalchemy.base import Base
from sqlalchemy import Table, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

install_course_test_di_stubs()

from src.courses.api.dependencies.assessment.assignment import create_revision
from src.courses.api.dependencies.catalog.lesson import move_lesson, update_lesson
from src.courses.api.dependencies.catalog.module import move_module
from src.courses.api.dependencies.enrollment.member import sign_course
from src.courses.application.assessment.dtos.assignment import CreateAssignmentRevisionDTO
from src.courses.application.catalog.dtos.lesson import MoveLessonDTO, UpdateLessonDTO
from src.courses.application.catalog.dtos.module import CopyModuleDTO, MoveModuleDTO
from src.courses.application.catalog.dtos.position import RelativePosition
from src.courses.application.catalog.dtos.version import (
    CreateCourseVersionDTO,
    UpdateCourseVersionDTO,
)
from src.courses.application.catalog.repos.course import CourseRepository
from src.courses.application.catalog.services.material_copy import copy_module
from src.courses.application.catalog.services.versioning import CourseVersioningService
from src.courses.application.enrollment.repos.member import MemberRepository
from src.courses.application.enrollment.services import InvitationService
from src.courses.domain.assessment.enums import AssignmentStatus, AssignmentType, UnitType
from src.courses.domain.enrollment.entities import Invitation
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.infra.assessment.database.models import (
    AssignmentAttemptOrm,
    AssignmentEvaluationOrm,
    AssignmentOrm,
    AssignmentVersionOrm,
)
from src.courses.infra.assessment.database.repos.assignment import SqlAssignmentRepository
from src.courses.infra.assessment.database.repos.version import SqlAssignmentVersionRepository
from src.courses.infra.catalog.database.models import (
    CourseOrm,
    CourseVersionOrm,
    LessonOrm,
    ModuleOrm,
)
from src.courses.infra.catalog.database.repos.course import SqlCourseRepository
from src.courses.infra.catalog.database.repos.lesson import SqlLessonRepository
from src.courses.infra.catalog.database.repos.module import SqlModuleRepository
from src.courses.infra.catalog.database.repos.version import SqlCourseVersionRepository
from src.courses.infra.enrollment.database.mappers import InvitationMapper
from src.courses.infra.enrollment.database.models import InvitationOrm, MemberOrm
from src.courses.infra.enrollment.database.repos.invitation import SqlInvitationRepository
from src.courses.infra.enrollment.database.repos.member import SqlMemberRepository
from src.courses.infra.learning.database.models import (
    CourseProgressOrm,
    LessonProgressOrm,
    LessonTheorySessionOrm,
    ModuleProgressOrm,
)
from src.iam.application.dtos import Identity, IdentityType

DATABASE_URL = os.environ.get("COURSE_VERSIONING_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason=(
        "Set COURSE_VERSIONING_TEST_DATABASE_URL to the explicitly isolated PostgreSQL database"
    ),
)
TABLES = [
    CourseOrm.__table__,
    CourseVersionOrm.__table__,
    ModuleOrm.__table__,
    LessonOrm.__table__,
    AssignmentOrm.__table__,
    AssignmentVersionOrm.__table__,
    AssignmentAttemptOrm.__table__,
    AssignmentEvaluationOrm.__table__,
    MemberOrm.__table__,
    InvitationOrm.__table__,
    CourseProgressOrm.__table__,
    ModuleProgressOrm.__table__,
    LessonProgressOrm.__table__,
    LessonTheorySessionOrm.__table__,
]
TIMEOUT = 8
APPROVED_PORT = 5433
CREATED_VERSION_NUMBER = 2


def _checked_url(database_url: str):
    url = make_url(database_url)
    if (
        url.drivername != "postgresql+asyncpg"
        or url.host != "localhost"
        or url.port != APPROVED_PORT
        or url.database != "course_versioning_test"
        or url.username != "user"
    ):
        raise AssertionError("Refusing PostgreSQL URL outside the exact approved test target")
    return url


class _PauseAfterCourseLock:
    def __init__(self, repository, acquired: asyncio.Event, continue_operation: asyncio.Event):
        self.repository = repository
        self.acquired = acquired
        self.continue_operation = continue_operation

    def __getattr__(self, name):
        return getattr(self.repository, name)

    async def lock_for_update(self, course_id):
        course = await self.repository.lock_for_update(course_id)

        self.acquired.set()
        await self.continue_operation.wait()
        return course


def _service(
    session: AsyncSession,
    *,
    pause: bool = False,
    acquired: asyncio.Event | None = None,
    continue_operation: asyncio.Event | None = None,
) -> CourseVersioningService:
    course_repo = cast(CourseRepository, SqlCourseRepository(session))
    if pause:
        assert acquired is not None
        assert continue_operation is not None
        course_repo = cast(
            CourseRepository,
            _PauseAfterCourseLock(course_repo, acquired, continue_operation),
        )
    return CourseVersioningService(course_repo, SqlCourseVersionRepository(session), session)


async def _wait_until_blocked(
    factory: async_sessionmaker[AsyncSession], waiter_pid: int, holder_pid: int
) -> None:
    async def check() -> bool:
        async with factory() as observer:
            blocked_by = await observer.scalar(
                text(
                    "SELECT :holder = ANY(pg_blocking_pids(:waiter)) "
                    "FROM pg_stat_activity WHERE pid = :waiter"
                ),
                {"holder": holder_pid, "waiter": waiter_pid},
            )
            return blocked_by is True

    async def poll() -> None:
        while not await check():
            await asyncio.sleep(0.01)

    await asyncio.wait_for(poll(), timeout=TIMEOUT)


async def _backend_pid(session: AsyncSession) -> int:
    return int(await session.scalar(text("SELECT pg_backend_pid()")))


async def _run_in_isolated_schema(
    database_url: str,
    scenario: Callable[[async_sessionmaker[AsyncSession]], Awaitable[None]],
) -> None:
    _checked_url(database_url)
    schema = f"cv_race_{uuid4().hex}"
    engine = create_async_engine(database_url, pool_size=8, max_overflow=0)
    isolated_engine = engine.execution_options(schema_translate_map={None: schema})
    schema_created = False
    try:
        async with engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        schema_created = True
        async with isolated_engine.begin() as connection:
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(sync, tables=cast(list[Table], TABLES))
            )
        factory = async_sessionmaker(isolated_engine, expire_on_commit=False)
        await asyncio.wait_for(scenario(factory), timeout=TIMEOUT * 5)
    finally:
        try:
            if schema_created:
                async with engine.begin() as connection:
                    await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        finally:
            await engine.dispose()


async def _seed_course(
    factory: async_sessionmaker[AsyncSession], *, with_draft: bool
) -> tuple[UUID, UUID | None]:
    course_id, published_id = uuid4(), uuid4()
    draft_id = uuid4() if with_draft else None
    now = datetime.now(UTC)
    async with factory() as session:
        course = CourseOrm(
            id=course_id,
            creator_id=uuid4(),
            organization_id=uuid4(),
            visibility="private",
            enrollment_mode="open",
            published_version_id=None,
        )
        published = CourseVersionOrm(
            id=published_id,
            created_at=now,
            updated_at=now,
            course_id=course_id,
            version=1,
            title="published v1",
            description="seed",
            difficulty="beginner",
            tags=[],
            image_url=None,
            learning_objectives=[],
            course_settings={},
            assignment_settings={},
            status="published",
            changelog=None,
            published_at=now,
        )
        session.add_all([course, published])
        await session.flush()
        course.published_version_id = published_id
        if draft_id is not None:
            draft = CourseVersionOrm(
                id=draft_id,
                created_at=now,
                updated_at=now,
                course_id=course_id,
                version=2,
                title="draft v2",
                description="ready",
                difficulty="beginner",
                tags=[],
                image_url=None,
                learning_objectives=[],
                course_settings={"completion_policy": "all_lessons"},
                assignment_settings={"practice_enabled": False, "tests_enabled": False},
                status="draft",
                changelog=None,
                published_at=None,
            )
            session.add(draft)
            await session.flush()
            module = ModuleOrm(
                id=uuid4(),
                course_version_id=draft_id,
                title="module",
                description="",
                rank="a",
                learning_objectives=[],
            )
            session.add(module)
            await session.flush()
            session.add(
                LessonOrm(
                    id=uuid4(),
                    module_id=module.id,
                    title="lesson",
                    description="",
                    rank="a",
                    learning_objectives=[],
                    content_blocks=[],
                )
            )
        await session.commit()
    return course_id, draft_id


async def _seeded_lesson_id(factory: async_sessionmaker[AsyncSession], version_id: UUID) -> UUID:
    async with factory() as session:
        return UUID(
            str(
                await session.scalar(
                    select(LessonOrm.id)
                    .join(ModuleOrm, ModuleOrm.id == LessonOrm.module_id)
                    .where(ModuleOrm.course_version_id == version_id)
                )
            )
        )


async def _seed_published_assignment(
    factory: async_sessionmaker[AsyncSession], version_id: UUID
) -> tuple[UUID, UUID, UUID]:
    now = datetime.now(UTC)
    async with factory() as session:
        lesson = await session.scalar(
            select(LessonOrm)
            .join(ModuleOrm, ModuleOrm.id == LessonOrm.module_id)
            .where(ModuleOrm.course_version_id == version_id)
        )
        assert lesson is not None
        assignment_id, revision_id = uuid4(), uuid4()
        session.add(
            AssignmentOrm(
                id=assignment_id,
                created_at=now,
                updated_at=now,
                course_version_id=version_id,
                type=AssignmentType.PRACTICE.value,
                source="teacher",
                status="published",
                unit_type=UnitType.LESSON.value,
                unit_id=lesson.id,
            )
        )
        await session.flush()
        session.add(
            AssignmentVersionOrm(
                id=revision_id,
                created_at=now,
                updated_at=now,
                assignment_id=assignment_id,
                version=1,
                title="revision one",
                description="original revision",
                content={
                    "type": "practice",
                    "instructions": "old",
                    "tasks": ["old task"],
                    "evaluation_criteria": [],
                    "submission_instructions": "submit",
                },
                rules={"required": True, "max_score": 10, "min_score": 0},
            )
        )
        await session.commit()
        return assignment_id, revision_id, lesson.id


def _revision_dto(title: str) -> CreateAssignmentRevisionDTO:
    return CreateAssignmentRevisionDTO.model_validate(
        {
            "title": title,
            "description": f"{title} description",
            "content": {
                "type": "practice",
                "instructions": f"{title} instructions",
                "tasks": [f"{title} task"],
                "evaluation_criteria": [f"{title} criterion"],
                "submission_instructions": f"{title} submission",
            },
            "rules": {
                "required": True,
                "max_score": 20,
                "min_score": 5,
            },
        }
    )


async def _assignment_revision(
    session: AsyncSession,
    course_id: UUID,
    assignment_id: UUID,
    dto: CreateAssignmentRevisionDTO,
    *,
    pause: bool = False,
    acquired: asyncio.Event | None = None,
    proceed: asyncio.Event | None = None,
    fail_after_insert: bool = False,
) -> None:
    course_repo: Any = SqlCourseRepository(session)
    if pause:
        assert acquired is not None and proceed is not None
        course_repo = _PauseAfterCourseLock(course_repo, acquired, proceed)
    version_repo: Any = SqlAssignmentVersionRepository(session)
    if fail_after_insert:
        base_repo = version_repo

        class FailAfterRevisionInsert:
            def __getattr__(self, name):
                return getattr(base_repo, name)

            async def create(self, revision) -> None:
                await base_repo.create(revision)
                await session.flush()
                row = (
                    await session.execute(
                        select(
                            AssignmentVersionOrm.version,
                            AssignmentVersionOrm.content,
                            AssignmentVersionOrm.rules,
                        ).where(AssignmentVersionOrm.id == revision.id)
                    )
                ).one()
                assert row == (2, revision.content, revision.rules)
                raise RuntimeError("injected failure after revision INSERT")

        version_repo = FailAfterRevisionInsert()
    await create_revision(
        assignment_id,
        dto,
        cast(Any, SqlAssignmentRepository(session)),
        cast(Any, version_repo),
        cast(Any, SqlCourseVersionRepository(session)),
        cast(Any, course_repo),
        cast(Any, SqlModuleRepository(session)),
        cast(Any, SqlLessonRepository(session)),
        session,
    )


async def _exercise_publish_assignment_revision_race(
    factory: async_sessionmaker[AsyncSession], *, revision_first: bool
) -> None:
    course_id, draft_id = await _seed_course(factory, with_draft=True)
    assert draft_id is not None
    assignment_id, original_revision_id, lesson_id = await _seed_published_assignment(
        factory, draft_id
    )
    acquired, proceed = asyncio.Event(), asyncio.Event()
    tasks: list[asyncio.Task[Any]] = []
    first: asyncio.Task[Any]
    second: asyncio.Task[Any]
    retry: asyncio.Task[Any]
    dto = _revision_dto("revision two")
    async with (
        factory() as first_session,
        factory() as second_session,
        factory() as retry_session,
    ):
        try:
            first_pid = await _backend_pid(first_session)
            second_pid = await _backend_pid(second_session)
            if revision_first:
                first = asyncio.create_task(
                    _assignment_revision(
                        first_session,
                        course_id,
                        assignment_id,
                        dto,
                        pause=True,
                        acquired=acquired,
                        proceed=proceed,
                    )
                )
                tasks.append(first)
                await asyncio.wait_for(acquired.wait(), timeout=TIMEOUT)
                second = asyncio.create_task(_service(second_session).publish(course_id, draft_id))
            else:
                first = asyncio.create_task(
                    _service(
                        first_session, pause=True, acquired=acquired, continue_operation=proceed
                    ).publish(course_id, draft_id)
                )
                tasks.append(first)
                await asyncio.wait_for(acquired.wait(), timeout=TIMEOUT)
                second = asyncio.create_task(
                    _assignment_revision(second_session, course_id, assignment_id, dto)
                )
            tasks.append(second)
            await _assert_waiter_blocked(factory, second, first_pid, second_pid)
            second.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(second, timeout=TIMEOUT)

            retry_pid = await _backend_pid(retry_session)
            if revision_first:
                retry = asyncio.create_task(_service(retry_session).publish(course_id, draft_id))
            else:
                retry = asyncio.create_task(
                    _assignment_revision(retry_session, course_id, assignment_id, dto)
                )
            tasks.append(retry)
            await _assert_waiter_blocked(factory, retry, first_pid, retry_pid)
            proceed.set()
            await asyncio.wait_for(first, timeout=TIMEOUT)
            if revision_first:
                published = await asyncio.wait_for(retry, timeout=TIMEOUT)
                assert published.id == draft_id
            else:
                with pytest.raises(InvalidStateError, match="draft program"):
                    await asyncio.wait_for(retry, timeout=TIMEOUT)
        finally:
            await _cancel_and_wait(tasks, proceed)

    async with factory() as verify:
        course = await verify.get(CourseOrm, course_id)
        assignment = await verify.get(AssignmentOrm, assignment_id)
        lesson = await verify.get(LessonOrm, lesson_id)
        assert lesson is not None
        module = await verify.get(ModuleOrm, lesson.module_id)
        assert (
            course is not None
            and assignment is not None
            and lesson is not None
            and module is not None
        )
        versions = list(
            (
                await verify.scalars(
                    select(CourseVersionOrm)
                    .where(CourseVersionOrm.course_id == course_id)
                    .order_by(CourseVersionOrm.version)
                )
            ).all()
        )
        revisions = list(
            (
                await verify.scalars(
                    select(AssignmentVersionOrm)
                    .where(AssignmentVersionOrm.assignment_id == assignment_id)
                    .order_by(AssignmentVersionOrm.version)
                )
            ).all()
        )
        assert [(row.version, row.status) for row in versions] == [
            (1, "archived"),
            (2, "published"),
        ]
        assert course.published_version_id == draft_id
        assert assignment.course_version_id == draft_id and assignment.unit_id == lesson.id
        assert assignment.status == "published"
        assert lesson.module_id == module.id and module.course_version_id == draft_id
        assert revisions[0].id == original_revision_id and revisions[0].version == 1
        assert revisions[0].title == "revision one"
        assert revisions[0].description == "original revision"
        assert revisions[0].content == {
            "type": "practice",
            "instructions": "old",
            "tasks": ["old task"],
            "evaluation_criteria": [],
            "submission_instructions": "submit",
        }
        assert revisions[0].rules == {"required": True, "max_score": 10, "min_score": 0}
        assert revisions[0].deleted_at is None
        latest = await SqlAssignmentVersionRepository(verify).read_latest_version(assignment_id)
        assert latest is not None
        if revision_first:
            assert latest.id == revisions[1].id and latest.version == 2
        else:
            assert latest.id == original_revision_id and latest.version == 1
        if revision_first:
            assert [(row.version, row.title) for row in revisions] == [
                (1, "revision one"),
                (2, "revision two"),
            ]
            assert revisions[1].description == "revision two description"
            assert revisions[1].content == dto.content.model_dump(mode="json")
            assert revisions[1].deleted_at is None
            assert revisions[1].rules == {
                "available_from": None,
                "due_at": None,
                "time_limit_seconds": None,
                "max_attempts": None,
                "required": True,
                "max_score": 20,
                "min_score": 5,
            }
        else:
            assert [(row.version, row.title) for row in revisions] == [(1, "revision one")]


@pytest.mark.parametrize(
    "revision_first", [True, False], ids=["revision-before-publish", "publish-before-revision"]
)
def test_publish_and_assignment_revision_are_serialized_on_postgresql(
    revision_first: bool,
) -> None:
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")
    _checked_url(DATABASE_URL)
    asyncio.run(
        _run_in_isolated_schema(
            DATABASE_URL,
            lambda factory: _exercise_publish_assignment_revision_race(
                factory, revision_first=revision_first
            ),
        )
    )


async def _exercise_assignment_revision_rollback(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    course_id, draft_id = await _seed_course(factory, with_draft=True)
    assert draft_id is not None
    assignment_id, original_revision_id, _ = await _seed_published_assignment(factory, draft_id)
    dto = _revision_dto("revision two")
    async with factory() as failed:
        with pytest.raises(RuntimeError, match="after revision INSERT"):
            await _assignment_revision(
                failed, course_id, assignment_id, dto, fail_after_insert=True
            )
        rows = list(
            (
                await failed.scalars(
                    select(AssignmentVersionOrm)
                    .where(AssignmentVersionOrm.assignment_id == assignment_id)
                    .order_by(AssignmentVersionOrm.version)
                )
            ).all()
        )
        assert [(row.version, row.title) for row in rows] == [(1, "revision one")]
    async with factory() as verify_rollback:
        rows = list(
            (
                await verify_rollback.scalars(
                    select(AssignmentVersionOrm)
                    .where(AssignmentVersionOrm.assignment_id == assignment_id)
                    .order_by(AssignmentVersionOrm.version)
                )
            ).all()
        )
        assert [(row.version, row.title) for row in rows] == [(1, "revision one")]
        assert rows[0].id == original_revision_id
        assert rows[0].description == "original revision"
        assert rows[0].content == {
            "type": "practice",
            "instructions": "old",
            "tasks": ["old task"],
            "evaluation_criteria": [],
            "submission_instructions": "submit",
        }
        assert rows[0].deleted_at is None
        latest_after_rollback = await SqlAssignmentVersionRepository(
            verify_rollback
        ).read_latest_version(assignment_id)
        assert latest_after_rollback is not None
        assert latest_after_rollback.id == original_revision_id
        assert latest_after_rollback.version == 1
    async with factory() as retry:
        await _assignment_revision(retry, course_id, assignment_id, dto)
    async with factory() as verify_retry:
        rows = list(
            (
                await verify_retry.scalars(
                    select(AssignmentVersionOrm)
                    .where(AssignmentVersionOrm.assignment_id == assignment_id)
                    .order_by(AssignmentVersionOrm.version)
                )
            ).all()
        )
        assert [(row.version, row.title) for row in rows] == [
            (1, "revision one"),
            (2, "revision two"),
        ]
        assert rows[0].id == original_revision_id
        assert rows[0].description == "original revision"
        assert rows[0].content == {
            "type": "practice",
            "instructions": "old",
            "tasks": ["old task"],
            "evaluation_criteria": [],
            "submission_instructions": "submit",
        }
        assert rows[0].deleted_at is None and rows[1].deleted_at is None
        assert rows[1].description == "revision two description"
        assert rows[1].content == dto.content.model_dump(mode="json")
        latest_after_retry = await SqlAssignmentVersionRepository(
            verify_retry
        ).read_latest_version(assignment_id)
        assert latest_after_retry is not None
        assert latest_after_retry.id == rows[1].id and latest_after_retry.version == 2
        assert rows[1].rules == {
            "available_from": None,
            "due_at": None,
            "time_limit_seconds": None,
            "max_attempts": None,
            "required": True,
            "max_score": 20,
            "min_score": 5,
        }


def test_assignment_revision_insert_rolls_back_and_retry_uses_next_number() -> None:
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")
    _checked_url(DATABASE_URL)
    asyncio.run(_run_in_isolated_schema(DATABASE_URL, _exercise_assignment_revision_rollback))


async def _lesson_edit(
    session: AsyncSession,
    course_id: UUID,
    lesson_id: UUID,
    *,
    pause: bool = False,
    acquired: asyncio.Event | None = None,
    proceed: asyncio.Event | None = None,
    fail_after_update: bool = False,
) -> None:
    course_repo: Any = SqlCourseRepository(session)
    if pause:
        assert acquired is not None and proceed is not None
        course_repo = _PauseAfterCourseLock(course_repo, acquired, proceed)
    lesson_repo: Any = SqlLessonRepository(session)
    if fail_after_update:
        base_repo = lesson_repo

        class FailAfterLessonUpdate:
            def __getattr__(self, name):
                return getattr(base_repo, name)

            async def update(self, lesson) -> None:
                await base_repo.update(lesson)
                await session.flush()
                persisted = (
                    await session.execute(
                        select(
                            LessonOrm.title,
                            LessonOrm.description,
                            LessonOrm.learning_objectives,
                            LessonOrm.estimated_time_minutes,
                            LessonOrm.content_blocks,
                        ).where(LessonOrm.id == lesson.id)
                    )
                ).one()
                assert persisted == (
                    "edited title",
                    "edited description",
                    ["edited objective"],
                    47,
                    [
                        {
                            "content_type": "text",
                            "md_content": "edited content",
                            "ai_generated": False,
                            "sources": [],
                        }
                    ],
                )
                raise RuntimeError("injected failure after lesson UPDATE")

        lesson_repo = FailAfterLessonUpdate()

    async def dispatch(_events):
        return None

    await update_lesson(
        lesson_id,
        UpdateLessonDTO(
            title="edited title",
            description="edited description",
            learning_objectives=["edited objective"],
            estimated_time_minutes=47,
            content_blocks=[
                {"content_type": "text", "md_content": "edited content", "ai_generated": False}
            ],
        ),
        repository=cast(Any, lesson_repo),
        module_repository=cast(Any, SqlModuleRepository(session)),
        course_repository=cast(Any, course_repo),
        version_repository=cast(Any, SqlCourseVersionRepository(session)),
        transaction=EventDispatcher(cast(Any, session), dispatch),
        session=cast(Any, session),
    )


async def _assert_waiter_blocked(
    factory: async_sessionmaker[AsyncSession],
    waiter: asyncio.Task,
    holder_pid: int,
    waiter_pid: int,
) -> None:
    assert not waiter.done()
    await _wait_until_blocked(factory, waiter_pid, holder_pid)


async def _cancel_and_wait(tasks: list[asyncio.Task], barrier: asyncio.Event) -> None:
    barrier.set()
    for task in tasks:
        if not task.done():
            task.cancel()
    if tasks:
        await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), timeout=TIMEOUT)


async def _exercise_create_race(factory: async_sessionmaker[AsyncSession]) -> None:
    course_id, _ = await _seed_course(factory, with_draft=False)
    acquired, proceed = asyncio.Event(), asyncio.Event()
    dto = CreateCourseVersionDTO(title="draft v2", description="created concurrently")
    tasks: list[asyncio.Task] = []

    async with (
        factory() as first_session,
        factory() as second_session,
        factory() as retry_session,
    ):
        try:
            first_pid = await _backend_pid(first_session)
            second_pid = await _backend_pid(second_session)
            first = asyncio.create_task(
                _service(
                    first_session,
                    pause=True,
                    acquired=acquired,
                    continue_operation=proceed,
                ).create_draft(course_id, dto)
            )
            tasks.append(first)
            await asyncio.wait_for(acquired.wait(), timeout=TIMEOUT)
            second = asyncio.create_task(_service(second_session).create_draft(course_id, dto))
            tasks.append(second)
            await _assert_waiter_blocked(factory, second, first_pid, second_pid)

            second.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(second, timeout=TIMEOUT)

            retry_pid = await _backend_pid(retry_session)
            retry = asyncio.create_task(_service(retry_session).create_draft(course_id, dto))
            tasks.append(retry)
            await _assert_waiter_blocked(factory, retry, first_pid, retry_pid)
            proceed.set()
            created = await asyncio.wait_for(first, timeout=TIMEOUT)
            assert created.version == CREATED_VERSION_NUMBER
            with pytest.raises(ValueError, match="already exists"):
                await asyncio.wait_for(retry, timeout=TIMEOUT)
        finally:
            await _cancel_and_wait(tasks, proceed)

    async with factory() as verify:
        rows = list(
            (
                await verify.scalars(
                    select(CourseVersionOrm)
                    .where(CourseVersionOrm.course_id == course_id)
                    .order_by(CourseVersionOrm.version)
                )
            ).all()
        )
        assert [(row.version, row.status) for row in rows] == [
            (1, "published"),
            (CREATED_VERSION_NUMBER, "draft"),
        ]
        assert len({row.version for row in rows}) == CREATED_VERSION_NUMBER
        course = await verify.get(CourseOrm, course_id)
        assert course is not None
        assert rows[0].id == course.published_version_id
        assert rows[1].title == "draft v2"


async def _exercise_publish_race(factory: async_sessionmaker[AsyncSession]) -> None:
    course_id, draft_id = await _seed_course(factory, with_draft=True)
    assert draft_id is not None
    acquired, proceed = asyncio.Event(), asyncio.Event()
    tasks: list[asyncio.Task] = []

    async with (
        factory() as first_session,
        factory() as second_session,
        factory() as retry_session,
    ):
        try:
            first_pid = await _backend_pid(first_session)
            second_pid = await _backend_pid(second_session)
            first = asyncio.create_task(
                _service(
                    first_session,
                    pause=True,
                    acquired=acquired,
                    continue_operation=proceed,
                ).publish(course_id, draft_id)
            )
            tasks.append(first)
            await asyncio.wait_for(acquired.wait(), timeout=TIMEOUT)
            second = asyncio.create_task(_service(second_session).publish(course_id, draft_id))
            tasks.append(second)
            await _assert_waiter_blocked(factory, second, first_pid, second_pid)

            second.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(second, timeout=TIMEOUT)

            retry_pid = await _backend_pid(retry_session)
            retry = asyncio.create_task(_service(retry_session).publish(course_id, draft_id))
            tasks.append(retry)
            await _assert_waiter_blocked(factory, retry, first_pid, retry_pid)
            proceed.set()
            published = await asyncio.wait_for(first, timeout=TIMEOUT)
            first_published_at = published.published_at
            assert first_published_at is not None
            retry_result = await asyncio.wait_for(retry, timeout=TIMEOUT)
            assert published.id == retry_result.id == draft_id
            assert retry_result.status.value == "published"
            assert retry_result.published_at == first_published_at
        finally:
            await _cancel_and_wait(tasks, proceed)

    async with factory() as verify:
        versions = list(
            (
                await verify.scalars(
                    select(CourseVersionOrm)
                    .where(CourseVersionOrm.course_id == course_id)
                    .order_by(CourseVersionOrm.version)
                )
            ).all()
        )
        course = await verify.get(CourseOrm, course_id)
        assert course is not None
        assert course.published_version_id == draft_id
        assert [(row.version, row.status) for row in versions] == [
            (1, "archived"),
            (CREATED_VERSION_NUMBER, "published"),
        ]
        assert sum(row.status == "published" for row in versions) == 1
        database_published_at = versions[1].published_at
        assert database_published_at is not None
        assert first_published_at == retry_result.published_at == database_published_at

    async with factory() as retry_session:
        repeated = await asyncio.wait_for(
            _service(retry_session).publish(course_id, draft_id), timeout=TIMEOUT
        )
        assert repeated.published_at == database_published_at

    async with factory() as verify_retry:
        rows = list(
            (
                await verify_retry.scalars(
                    select(CourseVersionOrm)
                    .where(CourseVersionOrm.course_id == course_id)
                    .order_by(CourseVersionOrm.version)
                )
            ).all()
        )
        assert rows[1].published_at == database_published_at
        assert rows[1].status == "published"
        course = await verify_retry.get(CourseOrm, course_id)
        assert course is not None
        assert course.published_version_id == draft_id
        assert len(rows) == CREATED_VERSION_NUMBER


@pytest.mark.parametrize(
    "scenario",
    [_exercise_create_race, _exercise_publish_race],
    ids=["two-draft-creations", "two-publishes"],
)
def test_course_version_races_are_serialized_on_postgresql(scenario) -> None:
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")
    _checked_url(DATABASE_URL)
    asyncio.run(_run_in_isolated_schema(DATABASE_URL, scenario))


async def _exercise_publish_enrollment_race(
    factory: async_sessionmaker[AsyncSession], *, enrollment_first: bool
) -> None:

    course_id, draft_id = await _seed_course(factory, with_draft=True)
    assert draft_id is not None
    user_id, organization_id = uuid4(), uuid4()
    async with factory() as seed:
        course = await seed.get(CourseOrm, course_id)
        assert course is not None
        course.organization_id = organization_id
        course.visibility = "public"
        course.enrollment_mode = "open"
        await seed.commit()
    identity = Identity(id=user_id, type=IdentityType.USER, organization_id=organization_id)
    first_acquired, release_first = asyncio.Event(), asyncio.Event()
    first_task: asyncio.Task
    waiter_task: asyncio.Task | None = None
    retry_task: asyncio.Task | None = None

    async def enroll(session: AsyncSession, *, pause: bool = False):
        repo = SqlCourseRepository(session)
        if pause:
            repo = cast(
                CourseRepository, _PauseAfterCourseLock(repo, first_acquired, release_first)
            )
        return await sign_course(
            cast(MemberRepository, SqlMemberRepository(session)),
            cast(CourseRepository, repo),
            SqlCourseVersionRepository(session),
            session,
            identity,
            course_id,
        )

    async def publish(session: AsyncSession, *, pause: bool = False):
        service = _service(
            session,
            pause=pause,
            acquired=first_acquired if pause else None,
            continue_operation=release_first if pause else None,
        )
        return await service.publish(course_id, draft_id)

    async with factory() as holder, factory() as waiter, factory() as retry:
        all_tasks: list[asyncio.Task] = []
        try:
            holder_pid, waiter_pid = await _backend_pid(holder), await _backend_pid(waiter)
            if enrollment_first:
                first_task = asyncio.create_task(enroll(holder, pause=True))
            else:
                first_task = asyncio.create_task(publish(holder, pause=True))
            all_tasks.append(first_task)
            await asyncio.wait_for(first_acquired.wait(), timeout=TIMEOUT)

            async def waiting_operation():
                if enrollment_first:
                    return await publish(waiter)
                return await enroll(waiter)

            waiter_task = asyncio.create_task(waiting_operation())
            all_tasks.append(waiter_task)
            await _assert_waiter_blocked(factory, waiter_task, holder_pid, waiter_pid)
            waiter_task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(waiter_task, timeout=TIMEOUT)

            retry_pid = await _backend_pid(retry)

            async def retry_operation():
                if enrollment_first:
                    return await publish(retry)
                return await enroll(retry)

            retry_task = asyncio.create_task(retry_operation())
            all_tasks.append(retry_task)
            await _assert_waiter_blocked(factory, retry_task, holder_pid, retry_pid)
            release_first.set()
            await asyncio.wait_for(first_task, timeout=TIMEOUT)
            await asyncio.wait_for(retry_task, timeout=TIMEOUT)
        finally:
            await _cancel_and_wait(all_tasks, release_first)

    async with factory() as verify:
        versions = list(
            (
                await verify.scalars(
                    select(CourseVersionOrm)
                    .where(CourseVersionOrm.course_id == course_id)
                    .order_by(CourseVersionOrm.version)
                )
            ).all()
        )
        course = await verify.get(CourseOrm, course_id)
        members = list(
            (
                await verify.scalars(
                    select(MemberOrm).where(
                        MemberOrm.course_id == course_id, MemberOrm.user_id == user_id
                    )
                )
            ).all()
        )
        assert course is not None
        assert len(members) == 1
        expected_version = versions[0].id if enrollment_first else draft_id
        assert members[0].course_version_id == expected_version
        assert course.published_version_id == draft_id
        assert [(v.version, v.status) for v in versions] == [(1, "archived"), (2, "published")]
        assert sum(v.status == "published" for v in versions) == 1
        assert len({member.id for member in members}) == 1


@pytest.mark.parametrize(
    "enrollment_first", [True, False], ids=["enrollment-lock-first", "publish-lock-first"]
)
def test_publish_and_self_enrollment_are_serialized_on_postgresql(enrollment_first: bool) -> None:
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")
    _checked_url(DATABASE_URL)
    asyncio.run(
        _run_in_isolated_schema(
            DATABASE_URL,
            lambda factory: _exercise_publish_enrollment_race(
                factory, enrollment_first=enrollment_first
            ),
        )
    )


async def _exercise_publish_invitation_race(
    factory: async_sessionmaker[AsyncSession], *, accept_first: bool
) -> None:
    course_id, draft_id = await _seed_course(factory, with_draft=True)
    assert draft_id is not None
    org_id, user_id = uuid4(), uuid4()
    token = f"race-invite-{uuid4().hex}"
    email = Email(f"{user_id}@example.com")
    async with factory() as seed:
        course = await seed.get(CourseOrm, course_id)
        assert course is not None
        course.organization_id = org_id
        invitation = Invitation.create(
            title="Pre-created student invite",
            course_id=course_id,
            email=email,
            invited_by=uuid4(),
            role=MemberRole.STUDENT,
        )
        invitation.token = token
        seed.add(InvitationMapper.to_model(invitation))
        await seed.commit()
    identity = Identity(id=user_id, type=IdentityType.USER, organization_id=org_id, email=email)
    acquired, release = asyncio.Event(), asyncio.Event()

    async def publish(session: AsyncSession, *, pause: bool = False):
        await session.execute(text("SET LOCAL lock_timeout = '4s'"))
        await session.execute(text("SET LOCAL statement_timeout = '6s'"))
        return await _service(
            session,
            pause=pause,
            acquired=acquired if pause else None,
            continue_operation=release if pause else None,
        ).publish(course_id, draft_id)

    def invitation_service(
        session: AsyncSession,
        *,
        accept_token: str = token,
        accepting_identity: Identity = identity,
        pause: bool = False,
        fail_before_commit: bool = False,
    ):
        course_repo = SqlCourseRepository(session)
        if pause:
            course_repo = cast(
                CourseRepository, _PauseAfterCourseLock(course_repo, acquired, release)
            )

        async def dispatch(_events):
            return None

        invitation_repo = SqlInvitationRepository(session)
        if fail_before_commit:
            base_invitation_repo = invitation_repo

            class FailBeforeInvitationUpdate:
                def __getattr__(self, name):
                    return getattr(base_invitation_repo, name)

                async def update(self, invite) -> None:
                    await base_invitation_repo.update(invite)
                    await session.flush()
                    current_member = await session.scalar(
                        select(MemberOrm).where(
                            MemberOrm.course_id == course_id,
                            MemberOrm.user_id == accepting_identity.id,
                            MemberOrm.deleted_at.is_(None),
                        )
                    )
                    current_invite = await session.scalar(
                        select(InvitationOrm).where(InvitationOrm.token == accept_token)
                    )
                    assert current_member is not None
                    assert current_invite is not None
                    assert current_invite.is_used is True
                    assert current_invite.used_at is not None
                    raise RuntimeError("injected pre-commit repository failure")

            invitation_repo = cast(Any, FailBeforeInvitationUpdate())

        return InvitationService(
            EventDispatcher(cast(Any, session), dispatch),
            cast(Any, invitation_repo),
            cast(Any, course_repo),
            SqlCourseVersionRepository(session),
            cast(Any, SqlMemberRepository(session)),
            cast(Any, None),
            cast(Any, None),
            session,
        )

    async def accept(
        session: AsyncSession,
        *,
        accept_token: str = token,
        accepting_identity: Identity = identity,
        pause: bool = False,
        fail: bool = False,
    ):
        await session.execute(text("SET LOCAL lock_timeout = '4s'"))
        await session.execute(text("SET LOCAL statement_timeout = '6s'"))
        return await invitation_service(
            session,
            accept_token=accept_token,
            accepting_identity=accepting_identity,
            pause=pause,
            fail_before_commit=fail,
        ).accept(accept_token, accepting_identity)

    async with factory() as holder, factory() as waiter, factory() as retry:
        tasks: list[asyncio.Task] = []
        try:
            holder_pid, waiter_pid = await _backend_pid(holder), await _backend_pid(waiter)
            first = asyncio.create_task(
                accept(holder, pause=True) if accept_first else publish(holder, pause=True)
            )
            tasks.append(first)
            try:
                await asyncio.wait_for(acquired.wait(), timeout=TIMEOUT)
            except TimeoutError:
                if first.done():
                    first.result()
                raise

            async def waiting():
                return await publish(waiter) if accept_first else await accept(waiter)

            second = asyncio.create_task(waiting())
            tasks.append(second)
            await _assert_waiter_blocked(factory, second, holder_pid, waiter_pid)
            second.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(second, timeout=TIMEOUT)

            retry_pid = await _backend_pid(retry)

            async def retry_operation():
                return await publish(retry) if accept_first else await accept(retry)

            retry_task = asyncio.create_task(retry_operation())
            tasks.append(retry_task)
            await _assert_waiter_blocked(factory, retry_task, holder_pid, retry_pid)
            release.set()
            await asyncio.wait_for(first, timeout=TIMEOUT)
            await asyncio.wait_for(retry_task, timeout=TIMEOUT)
        finally:
            await _cancel_and_wait(tasks, release)

    expected_version = None
    async with factory() as verify:
        course = await verify.get(CourseOrm, course_id)
        versions = list(
            (
                await verify.scalars(
                    select(CourseVersionOrm)
                    .where(CourseVersionOrm.course_id == course_id)
                    .order_by(CourseVersionOrm.version)
                )
            ).all()
        )
        member_rows = list(
            (
                await verify.scalars(
                    select(MemberOrm).where(
                        MemberOrm.course_id == course_id,
                        MemberOrm.user_id == user_id,
                        MemberOrm.deleted_at.is_(None),
                    )
                )
            ).all()
        )
        saved_invite = await verify.scalar(
            select(InvitationOrm).where(InvitationOrm.token == token)
        )
        assert course is not None and saved_invite is not None
        expected_version = versions[0].id if accept_first else draft_id
        assert len(member_rows) == 1 and member_rows[0].course_version_id == expected_version
        assert saved_invite.is_used and saved_invite.used_at is not None
        initial_member_id = member_rows[0].id
        verify_invite_used_at = saved_invite.used_at
        assert course.published_version_id == draft_id
        assert [(v.version, v.status) for v in versions] == [(1, "archived"), (2, "published")]

    async with factory() as repeat:
        with pytest.raises(NotFoundError):
            await invitation_service(repeat).accept(token, identity)
    async with factory() as verify_repeat:
        members = list(
            (
                await verify_repeat.scalars(
                    select(MemberOrm).where(
                        MemberOrm.course_id == course_id,
                        MemberOrm.user_id == user_id,
                        MemberOrm.deleted_at.is_(None),
                    )
                )
            ).all()
        )
        saved_invite = await verify_repeat.scalar(
            select(InvitationOrm).where(InvitationOrm.token == token)
        )
        assert len(members) == 1 and members[0].course_version_id == expected_version
        assert saved_invite is not None and saved_invite.is_used
        assert members[0].id == initial_member_id
        assert saved_invite.used_at == verify_invite_used_at

    rollback_user, rollback_token = uuid4(), f"rollback-invite-{uuid4().hex}"
    rollback_email = Email(f"{rollback_user}@example.com")
    rollback_identity = Identity(
        id=rollback_user, type=IdentityType.USER, organization_id=org_id, email=rollback_email
    )
    rollback_invitation = Invitation.create(
        title="Rollback invite",
        course_id=course_id,
        email=rollback_email,
        invited_by=uuid4(),
        role=MemberRole.STUDENT,
    )
    rollback_invitation.token = rollback_token
    async with factory() as seed:
        seed.add(InvitationMapper.to_model(rollback_invitation))
        await seed.commit()
    async with factory() as failed:
        with pytest.raises(RuntimeError, match="injected pre-commit repository"):
            await invitation_service(
                failed,
                accept_token=rollback_token,
                accepting_identity=rollback_identity,
                fail_before_commit=True,
            ).accept(rollback_token, rollback_identity)
        same_session_member = await failed.scalar(
            select(MemberOrm).where(
                MemberOrm.course_id == course_id,
                MemberOrm.user_id == rollback_user,
                MemberOrm.deleted_at.is_(None),
            )
        )
        same_session_invite = await failed.scalar(
            select(InvitationOrm).where(InvitationOrm.token == rollback_token)
        )
        assert same_session_member is None
        assert same_session_invite is not None
        assert same_session_invite.is_used is False
        assert same_session_invite.used_at is None
    async with factory() as verify_rollback:
        failed_member = await SqlMemberRepository(verify_rollback).read_with_course_id(
            rollback_user, course_id
        )
        unconsumed = await verify_rollback.scalar(
            select(InvitationOrm).where(InvitationOrm.token == rollback_token)
        )
        assert failed_member is None
        assert unconsumed is not None and not unconsumed.is_used and unconsumed.used_at is None
    async with factory() as retry_accept:
        await invitation_service(
            retry_accept, accept_token=rollback_token, accepting_identity=rollback_identity
        ).accept(rollback_token, rollback_identity)
    async with factory() as verify_success:
        retried_member = await SqlMemberRepository(verify_success).read_with_course_id(
            rollback_user, course_id
        )
        consumed = await verify_success.scalar(
            select(InvitationOrm).where(InvitationOrm.token == rollback_token)
        )
        assert retried_member is not None and retried_member.course_version_id == draft_id
        assert consumed is not None and consumed.is_used


async def _exercise_publish_lesson_race(
    factory: async_sessionmaker[AsyncSession], *, edit_first: bool
) -> None:
    course_id, draft_id = await _seed_course(factory, with_draft=True)
    assert draft_id is not None
    lesson_id = await _seeded_lesson_id(factory, draft_id)
    async with factory() as before_race:
        initial_lesson = await before_race.get(LessonOrm, lesson_id)
        assert initial_lesson is not None
        original_module_id, original_rank = initial_lesson.module_id, initial_lesson.rank
    acquired, release = asyncio.Event(), asyncio.Event()
    tasks: list[asyncio.Task] = []

    async with factory() as holder, factory() as waiter, factory() as retry:
        try:
            holder_pid, waiter_pid = await _backend_pid(holder), await _backend_pid(waiter)

            async def first_operation():
                if edit_first:
                    return await _lesson_edit(
                        holder,
                        course_id,
                        lesson_id,
                        pause=True,
                        acquired=acquired,
                        proceed=release,
                    )
                return await _service(
                    holder, pause=True, acquired=acquired, continue_operation=release
                ).publish(course_id, draft_id)

            first = asyncio.create_task(first_operation())
            tasks.append(first)
            await asyncio.wait_for(acquired.wait(), timeout=TIMEOUT)

            async def competing_operation(session: AsyncSession):
                if edit_first:
                    return await _service(session).publish(course_id, draft_id)
                return await _lesson_edit(session, course_id, lesson_id)

            second = asyncio.create_task(competing_operation(waiter))
            tasks.append(second)
            await _assert_waiter_blocked(factory, second, holder_pid, waiter_pid)
            second.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(second, timeout=TIMEOUT)

            retry_pid = await _backend_pid(retry)
            retried = asyncio.create_task(competing_operation(retry))
            tasks.append(retried)
            await _assert_waiter_blocked(factory, retried, holder_pid, retry_pid)
            release.set()
            await asyncio.wait_for(first, timeout=TIMEOUT)
            if edit_first:
                await asyncio.wait_for(retried, timeout=TIMEOUT)
            else:
                from ddf.domain.exceptions import InvalidStateError

                with pytest.raises(InvalidStateError):
                    await asyncio.wait_for(retried, timeout=TIMEOUT)
        finally:
            await _cancel_and_wait(tasks, release)

    async with factory() as verify:
        course = await verify.get(CourseOrm, course_id)
        versions = list(
            (
                await verify.scalars(
                    select(CourseVersionOrm)
                    .where(CourseVersionOrm.course_id == course_id)
                    .order_by(CourseVersionOrm.version)
                )
            ).all()
        )
        lesson = await verify.get(LessonOrm, lesson_id)
        module = await verify.get(ModuleOrm, original_module_id)
        assert course is not None and lesson is not None and module is not None
        assert course.published_version_id == draft_id
        assert [(row.version, row.status) for row in versions] == [
            (1, "archived"),
            (2, "published"),
        ]
        assert module.course_version_id == draft_id
        assert (lesson.module_id, lesson.rank) == (original_module_id, original_rank)
        if edit_first:
            assert (lesson.title, lesson.description) == ("edited title", "edited description")
            assert lesson.learning_objectives == ["edited objective"]
            assert lesson.estimated_time_minutes == 47
            assert lesson.content_blocks == [
                {
                    "content_type": "text",
                    "md_content": "edited content",
                    "ai_generated": False,
                    "sources": [],
                }
            ]
        else:
            assert (lesson.title, lesson.description) == ("lesson", "")
            assert lesson.learning_objectives == [] and lesson.estimated_time_minutes is None
            assert lesson.content_blocks == []

    async with factory() as verify_again:
        persisted = await verify_again.get(LessonOrm, lesson_id)
        assert persisted is not None
        assert (persisted.module_id, persisted.rank) == (original_module_id, original_rank)


def test_publish_and_lesson_edit_are_serialized_on_postgresql() -> None:
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")
    _checked_url(DATABASE_URL)
    for edit_first in (True, False):
        asyncio.run(
            _run_in_isolated_schema(
                DATABASE_URL,
                lambda factory, first=edit_first: _exercise_publish_lesson_race(
                    factory, edit_first=first
                ),
            )
        )


async def _exercise_lesson_edit_rollback(factory: async_sessionmaker[AsyncSession]) -> None:
    course_id, draft_id = await _seed_course(factory, with_draft=True)
    assert draft_id is not None
    lesson_id = await _seeded_lesson_id(factory, draft_id)
    async with factory() as failed:
        with pytest.raises(RuntimeError, match="after lesson UPDATE"):
            await _lesson_edit(failed, course_id, lesson_id, fail_after_update=True)
        unchanged = await failed.get(LessonOrm, lesson_id)
        assert unchanged is not None
        assert (unchanged.title, unchanged.description, unchanged.learning_objectives) == (
            "lesson",
            "",
            [],
        )
        assert unchanged.content_blocks == []
    async with factory() as verify:
        unchanged = await verify.get(LessonOrm, lesson_id)
        assert unchanged is not None and unchanged.title == "lesson"
        assert unchanged.description == "" and unchanged.learning_objectives == []
        assert unchanged.estimated_time_minutes is None and unchanged.content_blocks == []
    async with factory() as retry:
        await _lesson_edit(retry, course_id, lesson_id)
    async with factory() as verify_retry:
        updated = await verify_retry.get(LessonOrm, lesson_id)
        assert updated is not None and updated.title == "edited title"
        assert updated.description == "edited description"
        assert updated.learning_objectives == ["edited objective"]
        assert updated.estimated_time_minutes == 47
        assert updated.content_blocks[0]["md_content"] == "edited content"


def test_lesson_edit_rolls_back_after_update_and_can_retry_on_postgresql() -> None:
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")
    _checked_url(DATABASE_URL)
    asyncio.run(_run_in_isolated_schema(DATABASE_URL, _exercise_lesson_edit_rollback))


@pytest.mark.parametrize(
    "accept_first", [True, False], ids=["accept-lock-first", "publish-lock-first"]
)
def test_publish_and_invitation_accept_are_serialized_on_postgresql(accept_first: bool) -> None:
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")
    _checked_url(DATABASE_URL)
    asyncio.run(
        _run_in_isolated_schema(
            DATABASE_URL,
            lambda factory: _exercise_publish_invitation_race(factory, accept_first=accept_first),
        )
    )


async def _seed_copy_race_graph(factory: async_sessionmaker[AsyncSession]):
    course_id, draft_id = await _seed_course(factory, with_draft=True)
    module_id = uuid4()
    lesson_ids = [uuid4(), uuid4()]
    async with factory() as session:
        source_module = ModuleOrm(
            id=module_id,
            course_version_id=(
                await session.scalar(
                    select(CourseVersionOrm.id).where(
                        CourseVersionOrm.course_id == course_id, CourseVersionOrm.version == 1
                    )
                )
            ),
            title="source module",
            description="module description",
            rank="a",
            learning_objectives=["module-goal"],
        )
        session.add(source_module)
        await session.flush()
        lessons = [
            LessonOrm(
                id=lesson_id,
                module_id=module_id,
                title=f"lesson-{index}",
                description=f"description-{index}",
                rank=chr(97 + index),
                learning_objectives=[f"lesson-goal-{index}"],
                estimated_time_minutes=20 + index,
                content_blocks=[{"type": "rich", "data": {"nested": [index, "full"]}}],
            )
            for index, lesson_id in enumerate(lesson_ids)
        ]
        session.add_all(lessons)
        await session.flush()
        source_assignments = [
            AssignmentOrm(
                id=uuid4(),
                course_version_id=source_module.course_version_id,
                type=AssignmentType.PRACTICE.value,
                source="teacher",
                status="published",
                unit_type=unit_type,
                unit_id=unit_id,
            )
            for unit_type, unit_id in [
                (UnitType.MODULE.value, module_id),
                *((UnitType.LESSON.value, lesson_id) for lesson_id in lesson_ids),
            ]
        ]
        session.add_all(source_assignments)
        await session.flush()
        for assignment_index, assignment in enumerate(source_assignments):
            session.add_all(
                [
                    AssignmentVersionOrm(
                        id=uuid4(),
                        assignment_id=assignment.id,
                        version=number,
                        title=f"assignment-{assignment_index}-revision-{number}",
                        description=f"revision description {number}",
                        content={"payload": {"items": [assignment_index, number]}},
                        rules={"limits": [assignment_index, number]},
                    )
                    for number in (1, 2)
                ]
            )
        await session.commit()
    return course_id, draft_id, module_id, lesson_ids


async def _copy_into_draft(
    session: AsyncSession,
    course_id,
    draft_id,
    source_module_id,
    *,
    pause=False,
    acquired=None,
    continue_operation=None,
    module_repo=None,
):
    course_repo = SqlCourseRepository(session)
    if pause:
        course_repo = cast(
            CourseRepository, _PauseAfterCourseLock(course_repo, acquired, continue_operation)
        )
    return await copy_module(
        course_id,
        draft_id,
        CopyModuleDTO(source_module_id=source_module_id),
        course_repo=cast(CourseRepository, course_repo),
        version_repo=SqlCourseVersionRepository(session),
        module_repo=module_repo or SqlModuleRepository(session),
        session=session,
    )


async def _assert_copied_graph(
    factory,
    course_id,
    draft_id,
    source_module_id,
    source_lesson_ids,
    *,
    published: bool,
    copied: bool,
):
    async with factory() as session:
        course = await session.get(CourseOrm, course_id)
        versions = list(
            (
                await session.scalars(
                    select(CourseVersionOrm)
                    .where(CourseVersionOrm.course_id == course_id)
                    .order_by(CourseVersionOrm.version)
                )
            ).all()
        )
        assert [(v.version, v.status) for v in versions] == [
            (1, "archived" if published else "published"),
            (2, "published" if published else "draft"),
        ]
        assert course.published_version_id == (draft_id if published else versions[0].id)
        source_module = await session.get(ModuleOrm, source_module_id)
        assert source_module is not None
        assert (source_module.title, source_module.description, source_module.rank) == (
            "source module",
            "module description",
            "a",
        )
        assert source_module.learning_objectives == ["module-goal"]
        source_lessons = list(
            (
                await session.scalars(
                    select(LessonOrm)
                    .where(LessonOrm.module_id == source_module_id, LessonOrm.deleted_at.is_(None))
                    .order_by(LessonOrm.rank)
                )
            ).all()
        )
        assert [lesson.id for lesson in source_lessons] == source_lesson_ids
        for index, lesson in enumerate(source_lessons):
            assert (lesson.title, lesson.description, lesson.rank) == (
                f"lesson-{index}",
                f"description-{index}",
                chr(97 + index),
            )
            assert lesson.learning_objectives == [f"lesson-goal-{index}"]
            assert lesson.estimated_time_minutes == 20 + index
            assert lesson.content_blocks == [{"type": "rich", "data": {"nested": [index, "full"]}}]
        unit_indexes = {
            source_module_id: 0,
            **{lesson_id: i + 1 for i, lesson_id in enumerate(source_lesson_ids)},
        }
        source_assignments = list(
            (
                await session.scalars(
                    select(AssignmentOrm).where(
                        AssignmentOrm.course_version_id == versions[0].id,
                        AssignmentOrm.unit_id.in_([source_module_id, *source_lesson_ids]),
                        AssignmentOrm.deleted_at.is_(None),
                    )
                )
            ).all()
        )
        assert len(source_assignments) == 3
        for source_assignment in source_assignments:
            index = unit_indexes[source_assignment.unit_id]
            source_revisions = list(
                (
                    await session.scalars(
                        select(AssignmentVersionOrm)
                        .where(
                            AssignmentVersionOrm.assignment_id == source_assignment.id,
                            AssignmentVersionOrm.deleted_at.is_(None),
                        )
                        .order_by(AssignmentVersionOrm.version)
                    )
                ).all()
            )
            assert len(source_revisions) == 2
            for number, source_revision in enumerate(source_revisions, start=1):
                assert source_revision.version == number
                assert source_revision.title == f"assignment-{index}-revision-{number}"
                assert source_revision.description == f"revision description {number}"
                assert source_revision.content == {"payload": {"items": [index, number]}}
                assert source_revision.rules == {"limits": [index, number]}
        if not copied:
            baseline = list(
                (
                    await session.scalars(
                        select(ModuleOrm).where(
                            ModuleOrm.course_version_id == draft_id, ModuleOrm.deleted_at.is_(None)
                        )
                    )
                ).all()
            )
            assert len(baseline) == 1 and baseline[0].id != source_module_id
            assert (
                await session.scalar(
                    select(AssignmentOrm.id).where(
                        AssignmentOrm.course_version_id == draft_id,
                        AssignmentOrm.deleted_at.is_(None),
                    )
                )
                is None
            )
            source = await session.get(ModuleOrm, source_module_id)
            assert source is not None and source.course_version_id == versions[0].id
            assert source.title == "source module"
            assert source.rank == "a"
            assert source.learning_objectives == ["module-goal"]
            source_lessons = list(
                (
                    await session.scalars(
                        select(LessonOrm)
                        .where(
                            LessonOrm.module_id == source_module_id, LessonOrm.deleted_at.is_(None)
                        )
                        .order_by(LessonOrm.rank)
                    )
                ).all()
            )
            assert [item.id for item in source_lessons] == source_lesson_ids
            assert [item.content_blocks for item in source_lessons] == [
                [{"type": "rich", "data": {"nested": [index, "full"]}}] for index in range(2)
            ]
            source_assignments = list(
                (
                    await session.scalars(
                        select(AssignmentOrm).where(
                            AssignmentOrm.course_version_id == versions[0].id,
                            AssignmentOrm.unit_id.in_([source_module_id, *source_lesson_ids]),
                            AssignmentOrm.deleted_at.is_(None),
                        )
                    )
                ).all()
            )
            assert len(source_assignments) == 3
            source_revisions = list(
                (
                    await session.scalars(
                        select(AssignmentVersionOrm).where(
                            AssignmentVersionOrm.assignment_id.in_(
                                [a.id for a in source_assignments]
                            ),
                            AssignmentVersionOrm.deleted_at.is_(None),
                        )
                    )
                ).all()
            )
            assert len(source_revisions) == 6
            assert {(r.assignment_id, r.version) for r in source_revisions} == {
                (a.id, number) for a in source_assignments for number in (1, 2)
            }
            return
        modules = list(
            (
                await session.scalars(
                    select(ModuleOrm).where(
                        ModuleOrm.course_version_id == draft_id, ModuleOrm.deleted_at.is_(None)
                    )
                )
            ).all()
        )
        assert len(modules) == (2 if copied else 1)
        if not copied:
            assert all(module.id != source_module_id for module in modules)
            assert (
                await session.scalar(
                    select(AssignmentOrm.id).where(
                        AssignmentOrm.course_version_id == draft_id,
                        AssignmentOrm.deleted_at.is_(None),
                    )
                )
                is None
            )
            return
        copied_module = next(module for module in modules if module.title == "source module")
        assert copied_module.id != source_module_id
        assert copied_module.title == "source module"
        assert copied_module.learning_objectives == ["module-goal"]
        lessons = list(
            (
                await session.scalars(
                    select(LessonOrm)
                    .where(LessonOrm.module_id == copied_module.id, LessonOrm.deleted_at.is_(None))
                    .order_by(LessonOrm.rank)
                )
            ).all()
        )
        assert len(lessons) == len(source_lesson_ids) == 2
        assert len({lesson.id for lesson in lessons} | set(source_lesson_ids)) == 4
        for index, lesson in enumerate(lessons):
            assert lesson.title == f"lesson-{index}"
            assert lesson.description == f"description-{index}"
            assert lesson.rank == chr(97 + index)
            assert lesson.learning_objectives == [f"lesson-goal-{index}"]
            assert lesson.estimated_time_minutes == 20 + index
            assert lesson.content_blocks == [{"type": "rich", "data": {"nested": [index, "full"]}}]
        assignments = list(
            (
                await session.scalars(
                    select(AssignmentOrm).where(
                        AssignmentOrm.course_version_id == draft_id,
                        AssignmentOrm.deleted_at.is_(None),
                    )
                )
            ).all()
        )
        assert len(assignments) == 3
        assert {a.unit_id for a in assignments if a.unit_type == UnitType.MODULE.value} == {
            copied_module.id
        }
        assert {a.unit_id for a in assignments if a.unit_type == UnitType.LESSON.value} == {
            lesson.id for lesson in lessons
        }
        revisions = list(
            (
                await session.scalars(
                    select(AssignmentVersionOrm).where(
                        AssignmentVersionOrm.assignment_id.in_([a.id for a in assignments]),
                        AssignmentVersionOrm.deleted_at.is_(None),
                    )
                )
            ).all()
        )
        assert len(revisions) == 3
        assert {revision.version for revision in revisions} == {1}
        assert len({revision.id for revision in revisions}) == 3
        for assignment in assignments:
            revision = next(item for item in revisions if item.assignment_id == assignment.id)
            target_lesson = (
                await session.get(LessonOrm, assignment.unit_id)
                if assignment.unit_type == UnitType.LESSON.value
                else None
            )
            source_unit_id = (
                source_module_id
                if target_lesson is None
                else source_lesson_ids[lessons.index(target_lesson)]
            )
            source_assignment = await session.scalar(
                select(AssignmentOrm).where(
                    AssignmentOrm.unit_type == assignment.unit_type,
                    AssignmentOrm.unit_id == source_unit_id,
                )
            )
            assert source_assignment is not None and source_assignment.id != assignment.id
            source_latest = await session.scalar(
                select(AssignmentVersionOrm).where(
                    AssignmentVersionOrm.assignment_id == source_assignment.id,
                    AssignmentVersionOrm.version == 2,
                )
            )
            assert source_latest is not None
            assert revision.title == source_latest.title
            assert revision.description == source_latest.description
            assert revision.content == source_latest.content
            assert revision.rules == source_latest.rules


@pytest.mark.parametrize(
    "copy_first", [True, False], ids=["copy-lock-first", "publish-lock-first"]
)
def test_publish_and_module_copy_are_serialized_on_postgresql(copy_first: bool) -> None:
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")
    _checked_url(DATABASE_URL)

    async def scenario(factory):
        course_id, draft_id, source_module_id, source_lesson_ids = await _seed_copy_race_graph(
            factory
        )
        assert draft_id is not None
        acquired, proceed = asyncio.Event(), asyncio.Event()
        tasks: list[asyncio.Task[Any]] = []
        async with (
            factory() as first_session,
            factory() as second_session,
            factory() as retry_session,
        ):
            try:
                first_pid = await _backend_pid(first_session)
                second_pid = await _backend_pid(second_session)
                retry_pid = await _backend_pid(retry_session)
                assert len({first_pid, second_pid, retry_pid}) == 3
                if copy_first:
                    first = asyncio.create_task(
                        _copy_into_draft(
                            first_session,
                            course_id,
                            draft_id,
                            source_module_id,
                            pause=True,
                            acquired=acquired,
                            continue_operation=proceed,
                        )
                    )
                else:
                    first = asyncio.create_task(
                        _service(
                            first_session,
                            pause=True,
                            acquired=acquired,
                            continue_operation=proceed,
                        ).publish(course_id, draft_id)
                    )
                tasks.append(first)
                await asyncio.wait_for(acquired.wait(), timeout=TIMEOUT)
                if copy_first:
                    second = asyncio.create_task(
                        _service(second_session).publish(course_id, draft_id)
                    )
                else:
                    second = asyncio.create_task(
                        _copy_into_draft(
                            second_session,
                            course_id,
                            draft_id,
                            source_module_id,
                        )
                    )
                tasks.append(second)
                await _assert_waiter_blocked(factory, second, first_pid, second_pid)
                second.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.wait_for(second, timeout=TIMEOUT)

                if copy_first:
                    retry = asyncio.create_task(
                        _service(retry_session).publish(course_id, draft_id)
                    )
                else:
                    retry = asyncio.create_task(
                        _copy_into_draft(
                            retry_session,
                            course_id,
                            draft_id,
                            source_module_id,
                        )
                    )
                tasks.append(retry)
                await _assert_waiter_blocked(factory, retry, first_pid, retry_pid)
                proceed.set()
                await asyncio.wait_for(first, timeout=TIMEOUT)
                if copy_first:
                    published = await asyncio.wait_for(retry, timeout=TIMEOUT)
                    assert published.id == draft_id
                else:
                    with pytest.raises(InvalidStateError):
                        await asyncio.wait_for(retry, timeout=TIMEOUT)
            finally:
                await _cancel_and_wait(tasks, proceed)
        await _assert_copied_graph(
            factory,
            course_id,
            draft_id,
            source_module_id,
            source_lesson_ids,
            published=True,
            copied=copy_first,
        )

    asyncio.run(_run_in_isolated_schema(DATABASE_URL, scenario))


async def _exercise_module_copy_rollback(factory):
    course_id, draft_id, source_module_id, source_lesson_ids = await _seed_copy_race_graph(factory)
    assert draft_id is not None

    async with factory() as failed:
        base_repo = SqlModuleRepository(failed)

        class FailAfterTreeInsert:
            def __getattr__(self, name):
                return getattr(base_repo, name)

            async def copy_to_draft(self, *args, **kwargs):
                copied = await base_repo.copy_to_draft(*args, **kwargs)
                module_count = await failed.scalar(
                    select(func.count())
                    .select_from(ModuleOrm)
                    .where(
                        ModuleOrm.course_version_id == draft_id,
                        ModuleOrm.id != source_module_id,
                    )
                )
                lesson_count = await failed.scalar(
                    select(func.count())
                    .select_from(LessonOrm)
                    .where(
                        LessonOrm.module_id == copied.id,
                    )
                )
                assignment_count = await failed.scalar(
                    select(func.count())
                    .select_from(AssignmentOrm)
                    .where(
                        AssignmentOrm.course_version_id == draft_id,
                        AssignmentOrm.unit_id.in_(
                            [copied.id, *[lesson.id for lesson in copied.lessons]]
                        ),
                    )
                )
                revision_count = await failed.scalar(
                    select(func.count())
                    .select_from(AssignmentVersionOrm)
                    .where(
                        AssignmentVersionOrm.assignment_id.in_(
                            select(AssignmentOrm.id).where(
                                AssignmentOrm.course_version_id == draft_id,
                                AssignmentOrm.unit_id.in_(
                                    [copied.id, *[lesson.id for lesson in copied.lessons]]
                                ),
                            )
                        )
                    )
                )
                assert (module_count, lesson_count, assignment_count, revision_count) == (
                    2,
                    2,
                    3,
                    3,
                )
                raise RuntimeError("injected failure after module tree INSERT")

        with pytest.raises(RuntimeError, match="after module tree INSERT"):
            await _copy_into_draft(
                failed, course_id, draft_id, source_module_id, module_repo=FailAfterTreeInsert()
            )
        assert (
            await failed.scalar(
                select(func.count())
                .select_from(ModuleOrm)
                .where(
                    ModuleOrm.course_version_id == draft_id,
                    ModuleOrm.id != source_module_id,
                )
            )
            == 1
        )

    async with factory() as verify:
        assert (
            await verify.scalar(
                select(func.count())
                .select_from(ModuleOrm)
                .where(
                    ModuleOrm.course_version_id == draft_id,
                    ModuleOrm.id != source_module_id,
                )
            )
            == 1
        )
        assert (
            await verify.scalar(
                select(func.count())
                .select_from(AssignmentOrm)
                .where(
                    AssignmentOrm.course_version_id == draft_id,
                )
            )
            == 0
        )

    async with factory() as retry:
        await _copy_into_draft(retry, course_id, draft_id, source_module_id)
    await _assert_copied_graph(
        factory,
        course_id,
        draft_id,
        source_module_id,
        source_lesson_ids,
        published=False,
        copied=True,
    )


def test_module_copy_rollback_after_tree_insert_retries_once_on_postgresql() -> None:
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")
    _checked_url(DATABASE_URL)
    asyncio.run(_run_in_isolated_schema(DATABASE_URL, _exercise_module_copy_rollback))


async def _seed_v1_material(factory, course_id: UUID) -> tuple[UUID, UUID]:
    async with factory() as session:
        v1 = await session.scalar(
            select(CourseVersionOrm).where(
                CourseVersionOrm.course_id == course_id, CourseVersionOrm.version == 1
            )
        )
        assert v1 is not None
        module_id, lesson_id = uuid4(), uuid4()
        session.add(
            ModuleOrm(
                id=module_id,
                course_version_id=v1.id,
                title="v1 module",
                description="v1",
                rank="a",
                learning_objectives=[],
            )
        )
        await session.flush()
        session.add(
            LessonOrm(
                id=lesson_id,
                module_id=module_id,
                title="v1 lesson",
                description="v1",
                rank="a",
                learning_objectives=[],
                content_blocks=[{"text": "v1 unchanged"}],
            )
        )
        await session.commit()
        return module_id, lesson_id


async def _capture_draft_tree(
    factory, version_id: UUID
) -> dict[str, set[tuple[UUID, UUID | None]]]:
    async with factory() as session:
        modules = list(
            await session.execute(
                select(ModuleOrm.id).where(ModuleOrm.course_version_id == version_id)
            )
        )
        module_ids = {row.id for row in modules}
        lessons = list(
            await session.execute(
                select(LessonOrm.id, LessonOrm.module_id).where(
                    LessonOrm.module_id.in_(module_ids)
                )
            )
        )
        assignments = list(
            await session.execute(
                select(AssignmentOrm.id, AssignmentOrm.unit_id).where(
                    AssignmentOrm.course_version_id == version_id
                )
            )
        )
        assignment_ids = {row.id for row in assignments}
        revisions = list(
            await session.execute(
                select(AssignmentVersionOrm.id, AssignmentVersionOrm.assignment_id).where(
                    AssignmentVersionOrm.assignment_id.in_(assignment_ids)
                )
            )
        )
        captured = {
            "modules": {(row.id, None) for row in modules},
            "lessons": {(row.id, row.module_id) for row in lessons},
            "assignments": {(row.id, row.unit_id) for row in assignments},
            "revisions": {(row.id, row.assignment_id) for row in revisions},
        }
        assert all(captured.values())
        assert {parent_id for _, parent_id in captured["lessons"]} <= module_ids
        assert {unit_id for _, unit_id in captured["assignments"]} <= {
            lesson_id for lesson_id, _ in captured["lessons"]
        }
        assert {parent_id for _, parent_id in captured["revisions"]} == {
            assignment_id for assignment_id, _ in captured["assignments"]
        }
        return captured


async def _assert_draft_tree(factory, version_id: UUID, expected, *, deleted: bool) -> None:
    async with factory() as session:
        module_rows = list(
            await session.execute(
                select(ModuleOrm.id, ModuleOrm.deleted_at).where(
                    ModuleOrm.course_version_id == version_id
                )
            )
        )
        module_ids = {row.id for row in module_rows}
        lesson_rows = list(
            await session.execute(
                select(LessonOrm.id, LessonOrm.module_id, LessonOrm.deleted_at).where(
                    LessonOrm.module_id.in_(module_ids)
                )
            )
        )
        assignment_rows = list(
            await session.execute(
                select(AssignmentOrm.id, AssignmentOrm.unit_id, AssignmentOrm.deleted_at).where(
                    AssignmentOrm.course_version_id == version_id
                )
            )
        )
        assignment_ids = {row.id for row in assignment_rows}
        revision_rows = list(
            await session.execute(
                select(
                    AssignmentVersionOrm.id,
                    AssignmentVersionOrm.assignment_id,
                    AssignmentVersionOrm.deleted_at,
                ).where(AssignmentVersionOrm.assignment_id.in_(assignment_ids))
            )
        )
        actual = {
            "modules": {(row.id, None) for row in module_rows},
            "lessons": {(row.id, row.module_id) for row in lesson_rows},
            "assignments": {(row.id, row.unit_id) for row in assignment_rows},
            "revisions": {(row.id, row.assignment_id) for row in revision_rows},
        }
        assert actual == expected
        for rows in (module_rows, lesson_rows, assignment_rows, revision_rows):
            assert rows
            assert all((row.deleted_at is not None) is deleted for row in rows)


async def _exercise_publish_delete_draft_race(factory, *, delete_first: bool) -> None:
    course_id, draft_id = await _seed_course(factory, with_draft=True)
    assert draft_id is not None
    v1_module_id, v1_lesson_id = await _seed_v1_material(factory, course_id)
    await _seed_published_assignment(factory, draft_id)
    draft_tree = await _capture_draft_tree(factory, draft_id)
    acquired, proceed = asyncio.Event(), asyncio.Event()
    tasks: list[asyncio.Task[Any]] = []
    async with factory() as first_session, factory() as second_session, factory() as retry_session:
        try:
            first_pid = await _backend_pid(first_session)
            second_pid = await _backend_pid(second_session)
            retry_pid = await _backend_pid(retry_session)
            assert len({first_pid, second_pid, retry_pid}) == 3

            async def first_operation():
                service = _service(
                    first_session, pause=True, acquired=acquired, continue_operation=proceed
                )
                if delete_first:
                    await service.delete_draft(course_id, draft_id)
                else:
                    await service.publish(course_id, draft_id)

            first = asyncio.create_task(first_operation())
            tasks.append(first)
            await asyncio.wait_for(acquired.wait(), timeout=TIMEOUT)

            async def competing(session):
                service = _service(session)
                if delete_first:
                    return await service.publish(course_id, draft_id)
                return await service.delete_draft(course_id, draft_id)

            second = asyncio.create_task(competing(second_session))
            tasks.append(second)
            await _assert_waiter_blocked(factory, second, first_pid, second_pid)
            second.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(second, timeout=TIMEOUT)

            retry = asyncio.create_task(competing(retry_session))
            tasks.append(retry)
            await _assert_waiter_blocked(factory, retry, first_pid, retry_pid)
            proceed.set()
            await asyncio.wait_for(first, timeout=TIMEOUT)
            if delete_first:
                with pytest.raises(NotFoundError):
                    await asyncio.wait_for(retry, timeout=TIMEOUT)
            else:
                with pytest.raises(ValueError, match="Only draft"):
                    await asyncio.wait_for(retry, timeout=TIMEOUT)
        finally:
            await _cancel_and_wait(tasks, proceed)

    async with factory() as verify:
        course = await verify.get(CourseOrm, course_id)
        v1 = await verify.scalar(
            select(CourseVersionOrm).where(
                CourseVersionOrm.course_id == course_id, CourseVersionOrm.version == 1
            )
        )
        v2 = await verify.get(CourseVersionOrm, draft_id)
        assert course is not None and v1 is not None and v2 is not None
        assert course.published_version_id == (v1.id if delete_first else v2.id)
        assert v1.status == ("published" if delete_first else "archived")
        assert v1.deleted_at is None
        modules = list(
            await verify.scalars(select(ModuleOrm).where(ModuleOrm.course_version_id == draft_id))
        )
        lessons = list(
            await verify.scalars(
                select(LessonOrm)
                .join(ModuleOrm, ModuleOrm.id == LessonOrm.module_id)
                .where(ModuleOrm.course_version_id == draft_id)
            )
        )
        assignments = list(
            await verify.scalars(
                select(AssignmentOrm).where(AssignmentOrm.course_version_id == draft_id)
            )
        )
        revision_ids = select(AssignmentVersionOrm.id).where(
            AssignmentVersionOrm.assignment_id.in_(
                select(AssignmentOrm.id).where(AssignmentOrm.course_version_id == draft_id)
            )
        )
        revisions = list(
            await verify.scalars(
                select(AssignmentVersionOrm).where(AssignmentVersionOrm.id.in_(revision_ids))
            )
        )
        assert len(modules) == len(draft_tree["modules"])
        assert len(lessons) == len(draft_tree["lessons"])
        assert len(assignments) == len(draft_tree["assignments"])
        assert len(revisions) == len(draft_tree["revisions"])
        assert {("modules", row.id) for row in modules} == {
            ("modules", entity_id) for entity_id, _ in draft_tree["modules"]
        }
        assert {("lessons", row.id) for row in lessons} == {
            ("lessons", entity_id) for entity_id, _ in draft_tree["lessons"]
        }
        assert {("assignments", row.id) for row in assignments} == {
            ("assignments", entity_id) for entity_id, _ in draft_tree["assignments"]
        }
        assert {("revisions", row.id) for row in revisions} == {
            ("revisions", entity_id) for entity_id, _ in draft_tree["revisions"]
        }
        assert {("lessons", row.id, row.module_id) for row in lessons} == {
            ("lessons", entity_id, parent_id) for entity_id, parent_id in draft_tree["lessons"]
        }
        assert {("assignments", row.id, row.unit_id) for row in assignments} == {
            ("assignments", entity_id, parent_id)
            for entity_id, parent_id in draft_tree["assignments"]
        }
        assert {("revisions", row.id, row.assignment_id) for row in revisions} == {
            ("revisions", entity_id, parent_id) for entity_id, parent_id in draft_tree["revisions"]
        }
        if delete_first:
            assert v2.status == "draft" and v2.deleted_at is not None
            assert all(
                row.deleted_at is not None
                for row in [*modules, *lessons, *assignments, *revisions]
            )
            assert await SqlCourseVersionRepository(verify).next_number(course_id) == 3
        else:
            assert v2.status == "published" and v2.deleted_at is None
            assert all(
                row.deleted_at is None for row in [*modules, *lessons, *assignments, *revisions]
            )
        assert v1.title == "published v1" and v1.description == "seed"
        v1_module = await verify.get(ModuleOrm, v1_module_id)
        v1_lesson = await verify.get(LessonOrm, v1_lesson_id)
        assert v1_module is not None and v1_module.deleted_at is None
        assert v1_module.title == "v1 module" and v1_module.description == "v1"
        assert v1_lesson is not None and v1_lesson.deleted_at is None
        assert v1_lesson.content_blocks == [{"text": "v1 unchanged"}]

    if delete_first:
        async with factory() as create_next:
            next_version = await _service(create_next).create_draft(
                course_id, CreateCourseVersionDTO(title="draft v3", description="after delete")
            )
            assert next_version.version == 3
        async with factory() as verify_next:
            course = await verify_next.get(CourseOrm, course_id)
            deleted_v2 = await verify_next.get(CourseVersionOrm, draft_id)
            v3 = await verify_next.scalar(
                select(CourseVersionOrm).where(
                    CourseVersionOrm.course_id == course_id, CourseVersionOrm.version == 3
                )
            )
            assert course is not None and deleted_v2 is not None and v3 is not None
            assert course.published_version_id == v1.id
            assert deleted_v2.deleted_at is not None and deleted_v2.status == "draft"
            assert v3.deleted_at is None and v3.status == "draft"


@pytest.mark.parametrize("delete_first", [True, False])
def test_publish_and_delete_draft_are_serialized_on_postgresql(delete_first: bool) -> None:
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")
    _checked_url(DATABASE_URL)
    asyncio.run(
        _run_in_isolated_schema(
            DATABASE_URL,
            lambda factory: _exercise_publish_delete_draft_race(
                factory, delete_first=delete_first
            ),
        )
    )


async def _exercise_delete_draft_rollback(factory) -> None:
    course_id, draft_id = await _seed_course(factory, with_draft=True)
    assert draft_id is not None
    await _seed_published_assignment(factory, draft_id)
    draft_tree = await _capture_draft_tree(factory, draft_id)
    async with factory() as failed:
        base_repo = SqlCourseVersionRepository(failed)

        class FailAfterSoftDelete:
            def __getattr__(self, name):
                return getattr(base_repo, name)

            async def delete_draft(self, version_id):
                await base_repo.delete_draft(version_id)
                rows = await failed.execute(
                    select(CourseVersionOrm.id, CourseVersionOrm.deleted_at).where(
                        CourseVersionOrm.id == version_id
                    )
                )
                version_row = rows.one()
                assert version_row.deleted_at is not None
                for entity in (ModuleOrm, LessonOrm, AssignmentOrm, AssignmentVersionOrm):
                    assert (
                        await failed.scalar(
                            select(func.count())
                            .select_from(entity)
                            .where(entity.deleted_at.is_not(None))
                        )
                        >= 1
                    )
                raise RuntimeError("injected failure after soft-delete UPDATEs")

        with pytest.raises(RuntimeError, match="after soft-delete UPDATEs"):
            await CourseVersioningService(
                SqlCourseRepository(failed), cast(Any, FailAfterSoftDelete()), failed
            ).delete_draft(course_id, draft_id)
        assert (
            await failed.scalar(
                select(func.count())
                .select_from(CourseVersionOrm)
                .where(CourseVersionOrm.id == draft_id, CourseVersionOrm.deleted_at.is_(None))
            )
            == 1
        )

    await _assert_draft_tree(factory, draft_id, draft_tree, deleted=False)
    async with factory() as verify:
        course = await verify.get(CourseOrm, course_id)
        version = await verify.get(CourseVersionOrm, draft_id)
        assert course is not None and version is not None
        assert version.deleted_at is None and version.status == "draft"
        assert course.published_version_id is not None
        published_id = course.published_version_id
        assert await SqlCourseVersionRepository(verify).next_number(course_id) == 3

    async with factory() as retry:
        await _service(retry).delete_draft(course_id, draft_id)
    await _assert_draft_tree(factory, draft_id, draft_tree, deleted=True)
    async with factory() as create_next:
        next_version = await _service(create_next).create_draft(
            course_id, CreateCourseVersionDTO(title="draft v3", description="after delete")
        )
        assert next_version.version == 3
    async with factory() as verify:
        course = await verify.get(CourseOrm, course_id)
        deleted_v2 = await verify.get(CourseVersionOrm, draft_id)
        v3 = await verify.scalar(
            select(CourseVersionOrm).where(
                CourseVersionOrm.course_id == course_id, CourseVersionOrm.version == 3
            )
        )
        assert course is not None and deleted_v2 is not None and v3 is not None
        assert course.published_version_id == published_id
        assert deleted_v2.deleted_at is not None and deleted_v2.status == "draft"
        assert v3.deleted_at is None and v3.status == "draft"
        assert v3.version == 3


async def _exercise_delete_edit_lesson_race(factory, *, delete_first: bool) -> None:
    course_id, draft_id = await _seed_course(factory, with_draft=True)
    assert draft_id is not None
    lesson_id = await _seeded_lesson_id(factory, draft_id)
    _, v1_lesson_id = await _seed_v1_material(factory, course_id)
    async with factory() as initial:
        lesson = await initial.get(LessonOrm, lesson_id)
        assert lesson is not None
        original = {
            "title": lesson.title,
            "description": lesson.description,
            "learning_objectives": lesson.learning_objectives,
            "estimated_time_minutes": lesson.estimated_time_minutes,
            "content_blocks": lesson.content_blocks,
            "rank": lesson.rank,
            "module_id": lesson.module_id,
        }
        module = await initial.get(ModuleOrm, lesson.module_id)
        assert module is not None
        original_module_id = module.id

    acquired, proceed = asyncio.Event(), asyncio.Event()
    tasks: list[asyncio.Task[Any]] = []
    async with (
        factory() as first_session,
        factory() as competing_session,
        factory() as retry_session,
    ):
        try:
            first_pid = await _backend_pid(first_session)
            competing_pid = await _backend_pid(competing_session)
            retry_pid = await _backend_pid(retry_session)
            assert len({first_pid, competing_pid, retry_pid}) == 3

            async def first_operation() -> None:
                if delete_first:
                    await _service(
                        first_session,
                        pause=True,
                        acquired=acquired,
                        continue_operation=proceed,
                    ).delete_draft(course_id, draft_id)
                else:
                    await _lesson_edit(
                        first_session,
                        course_id,
                        lesson_id,
                        pause=True,
                        acquired=acquired,
                        proceed=proceed,
                    )

            async def edit(session: AsyncSession) -> None:
                await _lesson_edit(session, course_id, lesson_id)

            async def delete(session: AsyncSession) -> None:
                await _service(session).delete_draft(course_id, draft_id)

            competing_operation = edit if delete_first else delete
            expected_failure = InvalidStateError if delete_first else None
            first = asyncio.create_task(first_operation())
            tasks.append(first)
            await asyncio.wait_for(acquired.wait(), timeout=TIMEOUT)

            competing_task = asyncio.create_task(competing_operation(competing_session))
            tasks.append(competing_task)
            await _assert_waiter_blocked(factory, competing_task, first_pid, competing_pid)
            competing_task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(competing_task, timeout=TIMEOUT)

            retry = asyncio.create_task(competing_operation(retry_session))
            tasks.append(retry)
            await _assert_waiter_blocked(factory, retry, first_pid, retry_pid)
            proceed.set()
            await asyncio.wait_for(first, timeout=TIMEOUT)
            if expected_failure is not None:
                with pytest.raises(expected_failure):
                    await asyncio.wait_for(retry, timeout=TIMEOUT)
            else:
                await asyncio.wait_for(retry, timeout=TIMEOUT)
        finally:
            await _cancel_and_wait(tasks, proceed)

    async with factory() as verify:
        course = await verify.get(CourseOrm, course_id)
        v1 = await verify.scalar(
            select(CourseVersionOrm).where(
                CourseVersionOrm.course_id == course_id, CourseVersionOrm.version == 1
            )
        )
        draft = await verify.get(CourseVersionOrm, draft_id)
        lesson = await verify.get(LessonOrm, lesson_id)
        assert course is not None and v1 is not None and draft is not None and lesson is not None
        assert course.published_version_id == v1.id
        assert v1.status == "published" and v1.deleted_at is None
        assert draft.status == "draft"
        assert lesson.id == lesson_id
        assert lesson.module_id == original["module_id"]
        assert lesson.rank == original["rank"]
        if delete_first:
            assert draft.deleted_at is not None and lesson.deleted_at is not None
            assert lesson.title == original["title"]
            assert lesson.description == original["description"]
            assert lesson.learning_objectives == original["learning_objectives"]
            assert lesson.estimated_time_minutes == original["estimated_time_minutes"]
            assert lesson.content_blocks == original["content_blocks"]
            assert await SqlCourseVersionRepository(verify).next_number(course_id) == 3
        else:
            assert draft.deleted_at is not None
            assert lesson.deleted_at is not None
            assert lesson.title == "edited title"
            assert lesson.description == "edited description"
            assert lesson.learning_objectives == ["edited objective"]
            assert lesson.estimated_time_minutes == 47
            assert lesson.content_blocks == [
                {
                    "content_type": "text",
                    "md_content": "edited content",
                    "ai_generated": False,
                    "sources": [],
                }
            ]
        modules = list(
            await verify.scalars(select(ModuleOrm).where(ModuleOrm.course_version_id == draft_id))
        )
        assert len(modules) == 1 and modules[0].id == original_module_id
        assert modules[0].deleted_at is not None
        assert lesson.deleted_at is not None
        assert lesson.rank == original["rank"] and lesson.module_id == original_module_id
        v1_lesson = await verify.get(LessonOrm, v1_lesson_id)
        assert v1_lesson is not None and v1_lesson.deleted_at is None
        assert v1_lesson.content_blocks == [{"text": "v1 unchanged"}]


@pytest.mark.parametrize("delete_first", [True, False])
def test_delete_draft_and_lesson_edit_are_serialized_on_postgresql(delete_first: bool) -> None:
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")
    _checked_url(DATABASE_URL)
    asyncio.run(
        _run_in_isolated_schema(
            DATABASE_URL,
            lambda factory: _exercise_delete_edit_lesson_race(factory, delete_first=delete_first),
        )
    )


def test_delete_draft_rolls_back_after_soft_delete_updates_and_retries_on_postgresql() -> None:
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")
    _checked_url(DATABASE_URL)
    asyncio.run(_run_in_isolated_schema(DATABASE_URL, _exercise_delete_draft_rollback))


async def _seed_rank_graph(factory):
    course_id, draft_id = await _seed_course(factory, with_draft=True)
    assert draft_id is not None
    async with factory() as session:
        modules = [uuid4() for _ in range(4)]
        lessons = [uuid4() for _ in range(4)]
        v1 = await session.scalar(
            select(CourseVersionOrm).where(
                CourseVersionOrm.course_id == course_id, CourseVersionOrm.version == 1
            )
        )
        assert v1 is not None
        v1_module, v1_lesson = uuid4(), uuid4()
        session.add_all(
            [
                ModuleOrm(
                    id=modules[0],
                    course_version_id=draft_id,
                    title="move-A",
                    description="",
                    rank="b",
                    learning_objectives=[],
                ),
                ModuleOrm(
                    id=modules[1],
                    course_version_id=draft_id,
                    title="move-B",
                    description="",
                    rank="c",
                    learning_objectives=[],
                ),
                ModuleOrm(
                    id=modules[2],
                    course_version_id=draft_id,
                    title="anchor",
                    description="",
                    rank="d",
                    learning_objectives=[],
                ),
                ModuleOrm(
                    id=modules[3],
                    course_version_id=draft_id,
                    title="target",
                    description="",
                    rank="e",
                    learning_objectives=[],
                ),
                ModuleOrm(
                    id=v1_module,
                    course_version_id=v1.id,
                    title="v1-module",
                    description="",
                    rank="a",
                    learning_objectives=[],
                ),
            ]
        )
        await session.flush()
        session.add_all(
            [
                LessonOrm(
                    id=lessons[0],
                    module_id=modules[0],
                    title="move-A",
                    description="",
                    rank="a",
                    learning_objectives=[],
                    content_blocks=[],
                ),
                LessonOrm(
                    id=lessons[1],
                    module_id=modules[1],
                    title="move-B",
                    description="",
                    rank="b",
                    learning_objectives=[],
                    content_blocks=[],
                ),
                LessonOrm(
                    id=lessons[2],
                    module_id=modules[3],
                    title="anchor",
                    description="",
                    rank="c",
                    learning_objectives=[],
                    content_blocks=[],
                ),
                LessonOrm(
                    id=lessons[3],
                    module_id=modules[3],
                    title="untouched",
                    description="",
                    rank="d",
                    learning_objectives=[],
                    content_blocks=[],
                ),
                LessonOrm(
                    id=v1_lesson,
                    module_id=v1_module,
                    title="v1-lesson",
                    description="",
                    rank="a",
                    learning_objectives=[],
                    content_blocks=[],
                ),
            ]
        )
        await session.commit()
    return course_id, draft_id, modules, lessons, v1_module, v1_lesson


async def _exercise_rank_move_race(factory, *, lessons_mode: bool, first_index: int) -> None:
    course_id, draft_id, modules, lessons, v1_module, v1_lesson = await _seed_rank_graph(factory)
    assert draft_id is not None
    first_id, second_id = (lessons[0], lessons[1]) if lessons_mode else (modules[0], modules[1])
    anchor_id = lessons[2] if lessons_mode else modules[2]
    acquired, proceed = asyncio.Event(), asyncio.Event()
    tasks: list[asyncio.Task[Any]] = []
    async with factory() as first, factory() as second, factory() as retry:
        first_pid, second_pid, retry_pid = (
            await _backend_pid(first),
            await _backend_pid(second),
            await _backend_pid(retry),
        )
        paused_course = cast(
            Any, _PauseAfterCourseLock(SqlCourseRepository(first), acquired, proceed)
        )

        async def do_move(session, item_id, *, pause=False):
            course_repo = paused_course if pause else cast(Any, SqlCourseRepository(session))
            if lessons_mode:

                async def dispatch(_events):
                    return None

                await move_lesson(
                    item_id,
                    MoveLessonDTO(
                        module_id=modules[3], position=RelativePosition(before_id=anchor_id)
                    ),
                    repository=cast(Any, SqlLessonRepository(session)),
                    module_repository=cast(Any, SqlModuleRepository(session)),
                    course_repository=course_repo,
                    version_repository=cast(Any, SqlCourseVersionRepository(session)),
                    transaction=EventDispatcher(cast(Any, session), dispatch),
                    session=cast(Any, session),
                )
            else:
                await move_module(
                    course_id,
                    draft_id,
                    item_id,
                    MoveModuleDTO(position=RelativePosition(before_id=anchor_id)),
                    course_repo,
                    cast(Any, SqlCourseVersionRepository(session)),
                    cast(Any, SqlModuleRepository(session)),
                    session,
                )

        first_item = (first_id, second_id)[first_index]
        second_item = (second_id, first_id)[first_index]
        try:
            first_task = asyncio.create_task(do_move(first, first_item, pause=True))
            tasks.append(first_task)
            await asyncio.wait_for(acquired.wait(), timeout=TIMEOUT)
            waiter = asyncio.create_task(do_move(second, second_item))
            tasks.append(waiter)
            await _assert_waiter_blocked(factory, waiter, first_pid, second_pid)
            waiter.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(waiter, timeout=TIMEOUT)
            retry_task = asyncio.create_task(do_move(retry, second_item))
            tasks.append(retry_task)
            await _assert_waiter_blocked(factory, retry_task, first_pid, retry_pid)
            proceed.set()
            await asyncio.wait_for(first_task, timeout=TIMEOUT)
            await asyncio.wait_for(retry_task, timeout=TIMEOUT)
        finally:
            await _cancel_and_wait(tasks, proceed)
    async with factory() as verify:
        course = await verify.get(CourseOrm, course_id)
        v1m, v1l = await verify.get(ModuleOrm, v1_module), await verify.get(LessonOrm, v1_lesson)
        assert course is not None and v1m is not None and v1l is not None
        assert v1m.course_version_id != draft_id and v1m.rank == "a" and v1l.module_id == v1_module
        if lessons_mode:
            rows = list(
                await verify.scalars(
                    select(LessonOrm)
                    .where(LessonOrm.module_id == modules[3], LessonOrm.deleted_at.is_(None))
                    .order_by(LessonOrm.rank)
                )
            )
            expected = [first_item, second_item, lessons[2], lessons[3]]
            assert [row.id for row in rows] == expected
            assert all(row.module_id == modules[3] for row in rows)
            assert len({row.rank for row in rows}) == len(rows)
            all_moved = [await verify.get(LessonOrm, ident) for ident in (lessons[0], lessons[1])]
            assert all(row is not None for row in all_moved)
        else:
            rows = list(
                await verify.scalars(
                    select(ModuleOrm)
                    .where(ModuleOrm.course_version_id == draft_id, ModuleOrm.deleted_at.is_(None))
                    .order_by(ModuleOrm.rank)
                )
            )
            base_module = await verify.scalar(
                select(ModuleOrm.id).where(
                    ModuleOrm.course_version_id == draft_id, ModuleOrm.title == "module"
                )
            )
            expected = [base_module, first_item, second_item, modules[2], modules[3]]
            assert [row.id for row in rows] == expected
            assert len({row.rank for row in rows}) == len(rows)
            moved_lessons = list(
                await verify.scalars(
                    select(LessonOrm).where(LessonOrm.module_id.in_([first_id, second_id]))
                )
            )
            assert {row.id for row in moved_lessons} == {lessons[0], lessons[1]}
            assert all(row.module_id in (modules[0], modules[1]) for row in moved_lessons)


@pytest.mark.parametrize("first_index", [0, 1], ids=["A-then-B", "B-then-A"])
def test_concurrent_module_rank_moves_to_same_position(first_index: int) -> None:
    assert DATABASE_URL is not None
    _checked_url(DATABASE_URL)
    asyncio.run(
        _run_in_isolated_schema(
            DATABASE_URL,
            lambda factory: _exercise_rank_move_race(
                factory, lessons_mode=False, first_index=first_index
            ),
        )
    )


@pytest.mark.parametrize("first_index", [0, 1], ids=["A-then-B", "B-then-A"])
def test_concurrent_lesson_rank_moves_to_same_target_position(first_index: int) -> None:
    assert DATABASE_URL is not None
    _checked_url(DATABASE_URL)
    asyncio.run(
        _run_in_isolated_schema(
            DATABASE_URL,
            lambda factory: _exercise_rank_move_race(
                factory, lessons_mode=True, first_index=first_index
            ),
        )
    )


async def _exercise_publish_settings_race(factory, *, patch_first: bool) -> None:
    course_id, draft_id = await _seed_course(factory, with_draft=True)
    assert draft_id is not None
    acquired, proceed = asyncio.Event(), asyncio.Event()
    tasks: list[asyncio.Task[Any]] = []
    async with factory() as first, factory() as second, factory() as retry:
        first_pid, second_pid, retry_pid = (
            await _backend_pid(first),
            await _backend_pid(second),
            await _backend_pid(retry),
        )

        async def patch(session, *, pause=False):
            base_course = SqlCourseRepository(session)
            course_repo = (
                _PauseAfterCourseLock(base_course, acquired, proceed) if pause else base_course
            )
            await CourseVersioningService(
                cast(Any, course_repo), SqlCourseVersionRepository(session), session
            ).update_draft(
                course_id, draft_id, UpdateCourseVersionDTO(assignment_settings={"poolSize": 6})
            )

        async def publish(session, *, pause=False):
            base_course = SqlCourseRepository(session)
            course_repo = (
                _PauseAfterCourseLock(base_course, acquired, proceed) if pause else base_course
            )
            await CourseVersioningService(
                cast(Any, course_repo), SqlCourseVersionRepository(session), session
            ).publish(course_id, draft_id)

        first_op, second_op = (patch, publish) if patch_first else (publish, patch)
        try:
            first_task = asyncio.create_task(first_op(first, pause=True))
            tasks.append(first_task)
            await asyncio.wait_for(acquired.wait(), timeout=TIMEOUT)
            waiter = asyncio.create_task(second_op(second))
            tasks.append(waiter)
            await _assert_waiter_blocked(factory, waiter, first_pid, second_pid)
            waiter.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(waiter, timeout=TIMEOUT)
            retry_task = asyncio.create_task(second_op(retry))
            tasks.append(retry_task)
            await _assert_waiter_blocked(factory, retry_task, first_pid, retry_pid)
            proceed.set()
            await asyncio.wait_for(first_task, timeout=TIMEOUT)
            if patch_first:
                await asyncio.wait_for(retry_task, timeout=TIMEOUT)
            else:
                with pytest.raises(ValueError):
                    await asyncio.wait_for(retry_task, timeout=TIMEOUT)
        finally:
            await _cancel_and_wait(tasks, proceed)
    async with factory() as verify:
        course = await verify.get(CourseOrm, course_id)
        version = await verify.get(CourseVersionOrm, draft_id)
        assert course is not None and version is not None
        if patch_first:
            assert version.assignment_settings["pool_size"] == 6
            assert version.status == "published" and course.published_version_id == draft_id
        else:
            assert version.status == "published" and course.published_version_id == draft_id
            assert version.assignment_settings == {
                "practice_enabled": False,
                "tests_enabled": False,
            }


@pytest.mark.parametrize(
    "patch_first", [True, False], ids=["patch-before-publish", "publish-before-patch"]
)
def test_publish_and_settings_patch_are_serialized_on_postgresql(patch_first: bool) -> None:
    assert DATABASE_URL is not None
    _checked_url(DATABASE_URL)
    asyncio.run(
        _run_in_isolated_schema(
            DATABASE_URL,
            lambda factory: _exercise_publish_settings_race(factory, patch_first=patch_first),
        )
    )


async def _exercise_settings_readiness(factory) -> None:
    course_id, draft_id = await _seed_course(factory, with_draft=True)
    assert draft_id is not None
    async with factory() as patch_session:
        course_repo, version_repo = (
            SqlCourseRepository(patch_session),
            SqlCourseVersionRepository(patch_session),
        )
        await CourseVersioningService(
            cast(Any, course_repo), version_repo, patch_session
        ).update_draft(
            course_id, draft_id, UpdateCourseVersionDTO(assignment_settings={"testsEnabled": True})
        )
    async with factory() as publish_session:
        with pytest.raises(ValueError, match="published test assignment"):
            await CourseVersioningService(
                cast(Any, SqlCourseRepository(publish_session)),
                SqlCourseVersionRepository(publish_session),
                publish_session,
            ).publish(course_id, draft_id)
        assert publish_session.in_transaction() is False
    async with factory() as verify:
        course = await verify.get(CourseOrm, course_id)
        version = await verify.get(CourseVersionOrm, draft_id)
        assert course is not None and version is not None
        assert version.status == "draft" and course.published_version_id != draft_id
        assert version.assignment_settings["tests_enabled"] is True
        assert version.assignment_settings["practice_enabled"] is False


async def _exercise_settings_readiness_race(factory) -> None:
    course_id, draft_id = await _seed_course(factory, with_draft=True)
    assert draft_id is not None
    acquired, proceed = asyncio.Event(), asyncio.Event()
    tasks: list[asyncio.Task[Any]] = []
    async with factory() as patch_session, factory() as publish_session:
        patch_pid = await _backend_pid(patch_session)
        publish_pid = await _backend_pid(publish_session)

        async def patch() -> None:
            await _service(
                patch_session, pause=True, acquired=acquired, continue_operation=proceed
            ).update_draft(
                course_id,
                draft_id,
                UpdateCourseVersionDTO(assignment_settings={"testsEnabled": True}),
            )

        async def publish() -> None:
            await _service(publish_session).publish(course_id, draft_id)

        try:
            patch_task = asyncio.create_task(patch())
            tasks.append(patch_task)
            await asyncio.wait_for(acquired.wait(), timeout=TIMEOUT)
            publish_task = asyncio.create_task(publish())
            tasks.append(publish_task)
            await _wait_until_blocked(factory, publish_pid, patch_pid)
            proceed.set()
            await asyncio.wait_for(patch_task, timeout=TIMEOUT)
            with pytest.raises(ValueError, match="published test assignment"):
                await asyncio.wait_for(publish_task, timeout=TIMEOUT)
            assert publish_session.in_transaction() is False
        finally:
            await _cancel_and_wait(tasks, proceed)

    async with factory() as verify:
        course = await verify.get(CourseOrm, course_id)
        version = await verify.get(CourseVersionOrm, draft_id)
        assert course is not None and version is not None
        assert version.status == "draft"
        assert course.published_version_id != draft_id
        assert version.assignment_settings["tests_enabled"] is True
        assert version.assignment_settings["practice_enabled"] is False
        assert (
            await verify.scalar(
                select(func.count())
                .select_from(CourseVersionOrm)
                .where(
                    CourseVersionOrm.course_id == course_id,
                    CourseVersionOrm.status == "published",
                )
            )
            == 1
        )


def test_settings_patch_can_make_publish_fail_readiness_on_postgresql() -> None:
    assert DATABASE_URL is not None
    _checked_url(DATABASE_URL)
    asyncio.run(_run_in_isolated_schema(DATABASE_URL, _exercise_settings_readiness))


def test_readiness_failure_waits_for_settings_patch_commit_on_postgresql() -> None:
    assert DATABASE_URL is not None
    _checked_url(DATABASE_URL)
    asyncio.run(_run_in_isolated_schema(DATABASE_URL, _exercise_settings_readiness_race))


async def _exercise_rank_move_rollback(factory, *, lessons_mode: bool) -> None:
    course_id, draft_id, modules, lessons, _, _ = await _seed_rank_graph(factory)
    assert draft_id is not None
    item_id = lessons[0] if lessons_mode else modules[0]
    anchor_id = lessons[2] if lessons_mode else modules[2]
    async with factory() as failing:
        base_repo = SqlLessonRepository(failing) if lessons_mode else SqlModuleRepository(failing)

        class FailAfterRankUpdate:
            def __getattr__(self, name):
                return getattr(base_repo, name)

            async def update(self, material):
                await base_repo.update(material)
                await failing.flush()
                if lessons_mode:
                    stored = await failing.get(LessonOrm, item_id)
                    assert stored is not None and stored.module_id == modules[3]
                else:
                    stored = await failing.get(ModuleOrm, item_id)
                    assert stored is not None and stored.rank != "b"
                raise RuntimeError("injected failure after rank UPDATE")

        async def dispatch(_events):
            return None

        with pytest.raises(RuntimeError, match="injected failure after rank UPDATE"):
            if lessons_mode:
                await move_lesson(
                    item_id,
                    MoveLessonDTO(
                        module_id=modules[3], position=RelativePosition(before_id=anchor_id)
                    ),
                    repository=cast(Any, FailAfterRankUpdate()),
                    module_repository=cast(Any, SqlModuleRepository(failing)),
                    course_repository=cast(Any, SqlCourseRepository(failing)),
                    version_repository=cast(Any, SqlCourseVersionRepository(failing)),
                    transaction=EventDispatcher(cast(Any, failing), dispatch),
                    session=cast(Any, failing),
                )
            else:
                await move_module(
                    course_id,
                    draft_id,
                    item_id,
                    MoveModuleDTO(position=RelativePosition(before_id=anchor_id)),
                    cast(Any, SqlCourseRepository(failing)),
                    cast(Any, SqlCourseVersionRepository(failing)),
                    cast(Any, FailAfterRankUpdate()),
                    failing,
                )
        assert failing.in_transaction() is False
    async with factory() as verify:
        original = await verify.get(LessonOrm if lessons_mode else ModuleOrm, item_id)
        assert original is not None
        if lessons_mode:
            assert original.module_id == modules[0] and original.rank == "a"
            await move_lesson(
                item_id,
                MoveLessonDTO(
                    module_id=modules[3], position=RelativePosition(before_id=anchor_id)
                ),
                repository=cast(Any, SqlLessonRepository(verify)),
                module_repository=cast(Any, SqlModuleRepository(verify)),
                course_repository=cast(Any, SqlCourseRepository(verify)),
                version_repository=cast(Any, SqlCourseVersionRepository(verify)),
                transaction=EventDispatcher(cast(Any, verify), dispatch),
                session=cast(Any, verify),
            )
        else:
            assert original.course_version_id == draft_id and original.rank == "b"
            await move_module(
                course_id,
                draft_id,
                item_id,
                MoveModuleDTO(position=RelativePosition(before_id=anchor_id)),
                cast(Any, SqlCourseRepository(verify)),
                cast(Any, SqlCourseVersionRepository(verify)),
                cast(Any, SqlModuleRepository(verify)),
                verify,
            )
    async with factory() as final:
        moved = await final.get(LessonOrm if lessons_mode else ModuleOrm, item_id)
        assert moved is not None
        if lessons_mode:
            assert moved.module_id == modules[3]
        else:
            assert moved.rank != "b"


@pytest.mark.parametrize("lessons_mode", [False, True], ids=["module", "lesson"])
def test_rank_move_rolls_back_after_actual_update_and_retries(lessons_mode: bool) -> None:
    assert DATABASE_URL is not None
    _checked_url(DATABASE_URL)
    asyncio.run(
        _run_in_isolated_schema(
            DATABASE_URL,
            lambda factory: _exercise_rank_move_rollback(factory, lessons_mode=lessons_mode),
        )
    )
