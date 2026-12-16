"""Opt-in PostgreSQL acceptance for published-version public reads."""

import asyncio
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from ddf.application.dtos import OffsetPagination
from ddf.infra.database.sqlalchemy.base import Base
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.courses.application.catalog.dtos.course import PublicCourseFilters
from src.courses.infra.assessment.database.models import AssignmentOrm, AssignmentVersionOrm
from src.courses.infra.catalog.database.models import CourseOrm, CourseVersionOrm, ModuleOrm
from src.courses.infra.catalog.database.repos.course import SqlCourseRepository

DATABASE_URL = os.environ.get("COURSE_VERSIONING_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set COURSE_VERSIONING_TEST_DATABASE_URL to an isolated PostgreSQL *_test database",
)


def test_catalog_and_card_use_one_current_published_version() -> None:
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")

    async def run() -> None:
        url = make_url(DATABASE_URL)
        if not url.database or not url.database.endswith("_test"):
            raise AssertionError("Refusing database URL unless the database name ends in _test")
        if not url.drivername.startswith("postgresql+"):
            raise AssertionError("Expected an async PostgreSQL driver")

        schema = f"course_public_{uuid4().hex}"
        engine = create_async_engine(DATABASE_URL)
        isolated = engine.execution_options(schema_translate_map={None: schema})
        tables = [
            CourseOrm.__table__,
            CourseVersionOrm.__table__,
            ModuleOrm.__table__,
            AssignmentOrm.__table__,
            AssignmentVersionOrm.__table__,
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
                now = datetime.now(UTC)
                course_id = uuid4()
                second_course_id, second_version_id = uuid4(), uuid4()
                versions = [uuid4(), uuid4(), uuid4()]
                course = CourseOrm(
                    id=course_id,
                    created_at=now,
                    updated_at=now,
                    creator_id=uuid4(),
                    organization_id=uuid4(),
                    visibility="public",
                    enrollment_mode="open",
                    popularity=0,
                    archived_at=None,
                    published_version_id=None,
                )
                second_course = CourseOrm(
                    id=second_course_id,
                    created_at=now,
                    updated_at=now,
                    creator_id=uuid4(),
                    organization_id=uuid4(),
                    visibility="public",
                    enrollment_mode="open",
                    popularity=0,
                    archived_at=None,
                    published_version_id=None,
                )
                session.add_all([course, second_course])
                session.add_all(
                    [
                        CourseVersionOrm(
                            id=version_id,
                            created_at=now,
                            updated_at=now,
                            course_id=course_id,
                            version=index,
                            title=f"version {index}",
                            description="",
                            difficulty="advanced" if index == 2 else "beginner",
                            tags=[f"tag-{index}"],
                            image_url=None,
                            learning_objectives=[],
                            course_settings={},
                            assignment_settings={},
                            status=("archived", "published", "draft")[index - 1],
                            changelog=None,
                            published_at=now if index == 2 else None,
                        )
                        for index, version_id in enumerate(versions, 1)
                    ]
                )
                session.add(
                    CourseVersionOrm(
                        id=second_version_id,
                        created_at=now,
                        updated_at=now,
                        course_id=second_course_id,
                        version=1,
                        title="other course",
                        description="",
                        difficulty="beginner",
                        tags=["other"],
                        image_url=None,
                        learning_objectives=[],
                        course_settings={},
                        assignment_settings={},
                        status="published",
                        changelog=None,
                        published_at=now,
                    )
                )
                await session.flush()
                course.published_version_id = versions[1]
                second_course.published_version_id = second_version_id
                session.add_all(
                    [
                        ModuleOrm(
                            id=uuid4(),
                            created_at=now,
                            updated_at=now,
                            course_version_id=version_id,
                            title=f"module {index}",
                            description="",
                            rank="a",
                            learning_objectives=[],
                        )
                        for index, version_id in enumerate(versions, 1)
                    ]
                    + [
                        ModuleOrm(
                            id=uuid4(),
                            created_at=now,
                            updated_at=now,
                            course_version_id=second_version_id,
                            title="other module",
                            description="",
                            rank="a",
                            learning_objectives=[],
                        )
                    ]
                )
                await session.commit()

                repo = SqlCourseRepository(session)
                first_page = await repo.find(OffsetPagination(page=1, size=1))
                second_page = await repo.find(OffsetPagination(page=2, size=1))
                assert first_page.meta.total == 2 and second_page.meta.total == 2
                assert len(first_page.items) == len(second_page.items) == 1
                assert first_page.items[0].id != second_page.items[0].id
                stale_filter = await repo.find(
                    OffsetPagination(page=1, size=10),
                    PublicCourseFilters(search="version 1"),
                )
                current_filter = await repo.find(
                    OffsetPagination(page=1, size=10),
                    PublicCourseFilters(search="version 2"),
                )
                assert stale_filter.meta.total == 0
                assert [item.id for item in current_filter.items] == [course_id]
                assert (
                    await repo.find(
                        OffsetPagination(page=1, size=10), PublicCourseFilters(tags=["tag-2"])
                    )
                ).meta.total == 1
                assert (
                    await repo.find(
                        OffsetPagination(page=1, size=10), PublicCourseFilters(tags=["tag-1"])
                    )
                ).meta.total == 0
                assert (
                    await repo.find(
                        OffsetPagination(page=1, size=10),
                        PublicCourseFilters(difficulty="advanced"),
                    )
                ).meta.total == 1
                card = await repo.get_by_id_basic_info(course_id)
                assert card is not None and card.id == course_id
                assert card.title == "version 2" and card.tags == ["tag-2"] and card.version == 2
                assert [item.title for item in card.modules] == ["module 2"]
                selected_version_id = course.published_version_id
                course.published_version_id = versions[2]
                version_two = await session.get(CourseVersionOrm, versions[1])
                version_three = await session.get(CourseVersionOrm, versions[2])
                assert version_two is not None and version_three is not None
                version_two.status = "archived"
                await session.flush()
                version_three.status = "published"
                version_three.published_at = now
                await session.commit()
                pinned_modules = await repo.select_modules_by_version_id(selected_version_id)
                assert [module.title for module in pinned_modules] == ["module 2"]
        finally:
            if created:
                async with engine.begin() as connection:
                    await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            await engine.dispose()

    asyncio.run(run())
