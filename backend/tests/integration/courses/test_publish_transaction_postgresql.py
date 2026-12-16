"""Opt-in PostgreSQL verification for atomic course-version publication."""

import asyncio
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from ddf.infra.database.sqlalchemy.base import Base
from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.courses.application.catalog.services.versioning import CourseVersioningService
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.infra.assessment.database.models import AssignmentOrm, AssignmentVersionOrm
from src.courses.infra.catalog.database.models import (
    CourseOrm,
    CourseVersionOrm,
    LessonOrm,
    ModuleOrm,
)
from src.courses.infra.catalog.database.repos.course import SqlCourseRepository
from src.courses.infra.catalog.database.repos.version import SqlCourseVersionRepository
from src.courses.infra.enrollment.database.models import MemberOrm
from src.courses.infra.learning.database.models import (
    CourseProgressOrm,
    LessonProgressOrm,
    LessonTheorySessionOrm,
    ModuleProgressOrm,
)

DATABASE_URL = os.environ.get("COURSE_VERSIONING_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set COURSE_VERSIONING_TEST_DATABASE_URL to an explicitly isolated PostgreSQL test database",
)


def test_publish_switch_is_atomic_and_retry_does_not_change_timestamp() -> None:
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")

    async def run() -> None:
        url = make_url(DATABASE_URL)
        if not url.database or not url.database.endswith("_test"):
            raise AssertionError("Refusing database URL unless the database name ends with _test")
        if not url.drivername.startswith("postgresql+"):
            raise AssertionError("Expected an async PostgreSQL driver")

        schema = f"course_publish_{uuid4().hex}"
        engine = create_async_engine(DATABASE_URL)
        isolated = engine.execution_options(schema_translate_map={None: schema})
        tables = [
            CourseOrm.__table__,
            CourseVersionOrm.__table__,
            ModuleOrm.__table__,
            LessonOrm.__table__,
            AssignmentOrm.__table__,
            AssignmentVersionOrm.__table__,
            MemberOrm.__table__,
            CourseProgressOrm.__table__,
            ModuleProgressOrm.__table__,
            LessonProgressOrm.__table__,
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

            factory = async_sessionmaker(isolated, expire_on_commit=False)
            async with factory() as session:
                course_id, old_id, new_id = uuid4(), uuid4(), uuid4()
                member_id, user_id = uuid4(), uuid4()
                first_published_at = datetime(2025, 1, 1, tzinfo=UTC)
                now = datetime.now(UTC)
                course_row = CourseOrm(
                    id=course_id,
                    creator_id=uuid4(),
                    organization_id=uuid4(),
                    visibility="private",
                    enrollment_mode="open",
                    published_version_id=None,
                )
                session.add(course_row)
                session.add_all(
                    [
                        CourseVersionOrm(
                            id=old_id,
                            created_at=now,
                            updated_at=now,
                            course_id=course_id,
                            version=1,
                            title="v1",
                            description="",
                            difficulty="beginner",
                            tags=[],
                            image_url=None,
                            learning_objectives=[],
                            course_settings={},
                            assignment_settings={},
                            status="published",
                            changelog=None,
                            published_at=first_published_at,
                        ),
                        CourseVersionOrm(
                            id=new_id,
                            created_at=now,
                            updated_at=now,
                            course_id=course_id,
                            version=2,
                            title="v2",
                            description="",
                            difficulty="beginner",
                            tags=[],
                            image_url=None,
                            learning_objectives=[],
                            course_settings={"completion_policy": "all_lessons"},
                            assignment_settings={
                                "practice_enabled": False,
                                "tests_enabled": False,
                            },
                            status="draft",
                            changelog=None,
                            published_at=None,
                        ),
                    ]
                )
                await session.flush()
                course_row.published_version_id = old_id
                await session.flush()
                module_id, lesson_id = uuid4(), uuid4()
                session.add(
                    ModuleOrm(
                        id=module_id,
                        course_version_id=new_id,
                        title="m",
                        description="",
                        rank="a",
                        learning_objectives=[],
                    )
                )
                await session.flush()
                session.add(
                    LessonOrm(
                        id=lesson_id,
                        module_id=module_id,
                        title="l",
                        description="",
                        rank="a",
                        learning_objectives=[],
                        content_blocks=[],
                    )
                )
                session.add(
                    MemberOrm(
                        id=member_id,
                        course_id=course_id,
                        course_version_id=old_id,
                        role="student",
                        user_id=user_id,
                    )
                )
                await session.commit()

                course_repo = SqlCourseRepository(session)
                version_repo = SqlCourseVersionRepository(session)

                class FailAfterArchive:
                    def __init__(self, repository):
                        self.repository = repository
                        self.update_count = 0

                    def __getattr__(self, name):
                        return getattr(self.repository, name)

                    async def update(self, version):
                        self.update_count += 1
                        if self.update_count == 2:
                            raise RuntimeError("injected failure after previous version update")
                        await self.repository.update(version)

                failing = CourseVersioningService(
                    course_repo, FailAfterArchive(version_repo), session
                )
                with pytest.raises(RuntimeError, match="injected failure"):
                    await failing.publish(course_id, new_id)
                old_after_rollback = await session.get(CourseVersionOrm, old_id)
                new_after_rollback = await session.get(CourseVersionOrm, new_id)
                course_after_rollback = await session.get(CourseOrm, course_id)
                assert old_after_rollback is not None and old_after_rollback.status == "published"
                assert new_after_rollback is not None and new_after_rollback.status == "draft"
                assert course_after_rollback is not None
                assert course_after_rollback.published_version_id == old_id

                service = CourseVersioningService(course_repo, version_repo, session)
                published = await service.publish(course_id, new_id)
                assert published.status is CourseVersionStatus.PUBLISHED

                old = await session.get(CourseVersionOrm, old_id)
                new = await session.get(CourseVersionOrm, new_id)
                course = await session.get(CourseOrm, course_id)
                member = await session.get(MemberOrm, member_id)
                assert old is not None and old.status == "archived"
                assert old.published_at == first_published_at
                assert (
                    new is not None and new.status == "published" and new.published_at is not None
                )
                assert course is not None and course.published_version_id == new_id
                assert member is not None and member.course_version_id == old_id

                timestamp = new.published_at
                repeated = await service.publish(course_id, new_id)
                assert repeated.published_at == timestamp
                assert (
                    await session.scalar(
                        select(CourseOrm.published_version_id).where(CourseOrm.id == course_id)
                    )
                    == new_id
                )
                await session.rollback()
        finally:
            if created:
                async with engine.begin() as connection:
                    await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            await engine.dispose()

    asyncio.run(run())
