"""Opt-in PostgreSQL checks for pinned-version lesson navigation and session ownership."""

import asyncio
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from ddf.application.exceptions import NotFoundError
from ddf.infra.database.sqlalchemy.base import Base
from sqlalchemy import text, update
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.courses.infra.catalog.database.models import (
    CourseOrm,
    CourseVersionOrm,
    LessonOrm,
    ModuleOrm,
)
from src.courses.infra.catalog.database.repos.lesson import SqlLessonRepository
from src.courses.infra.enrollment.database.models import MemberOrm
from src.courses.infra.enrollment.database.repos.member import SqlMemberRepository
from src.courses.infra.learning.database.models import LessonTheorySessionOrm
from src.courses.infra.learning.database.repos.theory_session import (
    SqlLessonTheorySessionRepository,
)

DATABASE_URL = os.environ.get("COURSE_VERSIONING_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set COURSE_VERSIONING_TEST_DATABASE_URL to an isolated PostgreSQL *_test database",
)


def test_previous_lesson_and_member_binding_are_limited_to_pinned_archive() -> None:
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")

    async def run() -> None:
        url = make_url(DATABASE_URL)
        if not url.database or not url.database.endswith("_test"):
            raise AssertionError("Refusing database URL unless the database name ends in _test")
        if not url.drivername.startswith("postgresql+"):
            raise AssertionError("Expected an async PostgreSQL driver")

        schema = f"learning_navigation_{uuid4().hex}"
        engine = create_async_engine(DATABASE_URL)
        isolated = engine.execution_options(schema_translate_map={None: schema})
        tables = [
            CourseOrm.__table__,
            CourseVersionOrm.__table__,
            ModuleOrm.__table__,
            LessonOrm.__table__,
            MemberOrm.__table__,
            LessonTheorySessionOrm.__table__,
        ]
        created = False
        try:
            async with engine.begin() as connection:
                await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
            created = True
            async with isolated.begin() as connection:
                await connection.run_sync(
                    lambda sync: Base.metadata.create_all(sync, tables=tables)
                )

            now = datetime.now(UTC)
            course_id, old_version, new_version, member_id = (uuid4() for _ in range(4))
            old_module_1, old_module_2, new_module = (uuid4() for _ in range(3))
            old_lesson_1, old_lesson_2, new_lesson = (uuid4() for _ in range(3))
            user_id = uuid4()
            async with async_sessionmaker(isolated, expire_on_commit=False)() as session:
                course = CourseOrm(
                    id=course_id,
                    created_at=now,
                    updated_at=now,
                    creator_id=uuid4(),
                    organization_id=uuid4(),
                    visibility="private",
                    enrollment_mode="open",
                    popularity=0,
                    archived_at=None,
                    published_version_id=None,
                )
                session.add(course)
                v1 = CourseVersionOrm(
                    id=old_version,
                    created_at=now,
                    updated_at=now,
                    course_id=course_id,
                    version=1,
                    title="Pinned v1",
                    description="",
                    difficulty="beginner",
                    tags=[],
                    image_url=None,
                    learning_objectives=[],
                    course_settings={"navigation_policy": "require_completion"},
                    assignment_settings={"practice_enabled": False, "tests_enabled": False},
                    status="published",
                    changelog=None,
                    published_at=now,
                )
                v2 = CourseVersionOrm(
                    id=new_version,
                    created_at=now,
                    updated_at=now,
                    course_id=course_id,
                    version=2,
                    title="Draft v2",
                    description="",
                    difficulty="beginner",
                    tags=[],
                    image_url=None,
                    learning_objectives=[],
                    course_settings={"navigation_policy": "free"},
                    assignment_settings={},
                    status="draft",
                    changelog=None,
                    published_at=None,
                )
                session.add_all([v1, v2])
                await session.flush()
                course.published_version_id = old_version
                await session.flush()
                session.add_all(
                    [
                        ModuleOrm(
                            id=old_module_1,
                            created_at=now,
                            updated_at=now,
                            course_version_id=old_version,
                            title="Old module 1",
                            description="",
                            rank="a",
                            learning_objectives=[],
                        ),
                        ModuleOrm(
                            id=old_module_2,
                            created_at=now,
                            updated_at=now,
                            course_version_id=old_version,
                            title="Old module 2",
                            description="",
                            rank="b",
                            learning_objectives=[],
                        ),
                        ModuleOrm(
                            id=new_module,
                            created_at=now,
                            updated_at=now,
                            course_version_id=new_version,
                            title="New module",
                            description="",
                            rank="a",
                            learning_objectives=[],
                        ),
                    ]
                )
                session.add_all(
                    [
                        LessonOrm(
                            id=old_lesson_1,
                            created_at=now,
                            updated_at=now,
                            module_id=old_module_1,
                            title="Old first",
                            description="",
                            rank="a",
                            learning_objectives=[],
                            estimated_time_minutes=None,
                            content_blocks=[],
                        ),
                        LessonOrm(
                            id=old_lesson_2,
                            created_at=now,
                            updated_at=now,
                            module_id=old_module_2,
                            title="Old second",
                            description="",
                            rank="a",
                            learning_objectives=[],
                            estimated_time_minutes=None,
                            content_blocks=[],
                        ),
                        LessonOrm(
                            id=new_lesson,
                            created_at=now,
                            updated_at=now,
                            module_id=new_module,
                            title="New lesson",
                            description="",
                            rank="a",
                            learning_objectives=[],
                            estimated_time_minutes=None,
                            content_blocks=[],
                        ),
                    ]
                )
                session.add(
                    MemberOrm(
                        id=member_id,
                        created_at=now,
                        updated_at=now,
                        course_id=course_id,
                        course_version_id=old_version,
                        role="student",
                        user_id=user_id,
                    )
                )
                await session.flush()
                theory_session_id = uuid4()
                session.add(
                    LessonTheorySessionOrm(
                        id=theory_session_id,
                        created_at=now,
                        updated_at=now,
                        lesson_id=old_lesson_1,
                        member_id=member_id,
                        completed_at=None,
                        active_time_seconds=34,
                        max_scroll_depth_percent=65,
                    )
                )
                await session.commit()

                v1.status = "archived"
                await session.flush()
                v2.status = "published"
                v2.published_at = now
                course.published_version_id = new_version
                await session.commit()
                course.archived_at = now
                await session.commit()

                lesson_repo = SqlLessonRepository(session)
                member_repo = SqlMemberRepository(session)
                theory_session_repo = SqlLessonTheorySessionRepository(session)
                assert await lesson_repo.read_previous_lesson_id(old_version, old_lesson_1) is None
                assert (
                    await lesson_repo.read_previous_lesson_id(old_version, old_lesson_2)
                    == old_lesson_1
                )
                with pytest.raises(NotFoundError):
                    await lesson_repo.read_previous_lesson_id(old_version, new_lesson)
                member = await member_repo.read_active_member_for_course(member_id, course_id)
                assert member is not None and member.course_version_id == old_version
                assert await member_repo.read_active_member_for_course(uuid4(), course_id) is None
                continued_session = await theory_session_repo.read(theory_session_id)
                assert continued_session is not None
                assert continued_session.lesson_id == old_lesson_1
                assert continued_session.member_id == member_id
                assert continued_session.active_time_seconds == 34
                assert await theory_session_repo.find(
                    lesson_id=old_lesson_1,
                    member_id=member_id,
                ) == [continued_session]
                continued_session.active_time_seconds = 91
                await theory_session_repo.update(continued_session)
                await session.commit()

                async with async_sessionmaker(
                    isolated, expire_on_commit=False
                )() as verify_session:
                    persisted = await SqlLessonTheorySessionRepository(verify_session).read(
                        theory_session_id
                    )
                    assert persisted is not None
                    assert persisted.active_time_seconds == 91

                await session.execute(
                    update(ModuleOrm).where(ModuleOrm.id == old_module_1).values(deleted_at=now)
                )
                await session.commit()
                assert await lesson_repo.read_previous_lesson_id(old_version, old_lesson_2) is None
        finally:
            if created:
                async with engine.begin() as connection:
                    await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            await engine.dispose()

    asyncio.run(run())
