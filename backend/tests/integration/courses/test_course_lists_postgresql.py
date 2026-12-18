"""Opt-in PostgreSQL checks for teacher and student course-list version selection."""

import asyncio
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from ddf.application.dtos import OffsetPagination
from ddf.infra.database.sqlalchemy.base import Base
from sqlalchemy import event, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.courses.infra.catalog.database.models import CourseOrm, CourseVersionOrm
from src.courses.infra.catalog.database.repos.course import SqlCourseRepository
from src.courses.infra.enrollment.database.models import MemberOrm

DATABASE_URL = os.environ.get("COURSE_VERSIONING_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set COURSE_VERSIONING_TEST_DATABASE_URL to an isolated PostgreSQL *_test database",
)


def test_teacher_and_student_course_lists_select_their_context_version() -> None:
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")

    async def run() -> None:
        url = make_url(DATABASE_URL)
        if not url.database or not url.database.endswith("_test"):
            raise AssertionError("Refusing database URL unless the database name ends in _test")
        if not url.drivername.startswith("postgresql+"):
            raise AssertionError("Expected an async PostgreSQL driver")

        schema = f"course_lists_{uuid4().hex}"
        engine = create_async_engine(DATABASE_URL)
        isolated = engine.execution_options(schema_translate_map={None: schema})
        tables = [CourseOrm.__table__, CourseVersionOrm.__table__, MemberOrm.__table__]
        created = False
        statements: list[str] = []

        def record(_conn, _cursor, statement, _params, _context, _executemany):
            if statement.lstrip().upper().startswith("SELECT"):
                statements.append(statement)

        event.listen(engine.sync_engine, "before_cursor_execute", record)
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
                now, user_id, org_id = datetime.now(UTC), uuid4(), uuid4()
                course_id, empty_course_id, generation_course_id = uuid4(), uuid4(), uuid4()
                version_ids = [uuid4(), uuid4(), uuid4()]
                generation_version_id = uuid4()
                course = CourseOrm(
                    id=course_id,
                    created_at=now,
                    updated_at=now,
                    creator_id=user_id,
                    organization_id=org_id,
                    visibility="private",
                    enrollment_mode="open",
                    popularity=0,
                    archived_at=None,
                    published_version_id=None,
                )
                generation_course = CourseOrm(
                    id=generation_course_id,
                    created_at=now,
                    updated_at=now,
                    creator_id=user_id,
                    organization_id=org_id,
                    visibility="private",
                    enrollment_mode="open",
                    popularity=0,
                    archived_at=None,
                    published_version_id=None,
                )
                empty_course = CourseOrm(
                    id=empty_course_id,
                    created_at=now,
                    updated_at=now,
                    creator_id=user_id,
                    organization_id=org_id,
                    visibility="private",
                    enrollment_mode="open",
                    popularity=0,
                    archived_at=None,
                    published_version_id=None,
                )
                session.add_all([course, empty_course, generation_course])
                session.add_all(
                    [
                        CourseVersionOrm(
                            id=version_ids[i],
                            created_at=now,
                            updated_at=now,
                            course_id=course_id,
                            version=i + 1,
                            title=f"v{i + 1}",
                            description=f"description {i + 1}",
                            difficulty="beginner",
                            tags=[f"tag-{i + 1}"],
                            image_url="https://image.test/published.png" if i == 1 else None,
                            learning_objectives=[],
                            course_settings={},
                            assignment_settings={},
                            status=("archived", "published", "draft")[i],
                            changelog=None,
                            published_at=now if i == 1 else None,
                        )
                        for i in range(3)
                    ]
                )
                await session.flush()
                session.add(
                    CourseVersionOrm(
                        id=generation_version_id,
                        created_at=now,
                        updated_at=now,
                        course_id=generation_course_id,
                        version=1,
                        title="generation",
                        description="generation description",
                        difficulty="beginner",
                        tags=[],
                        image_url=None,
                        learning_objectives=[],
                        course_settings={},
                        assignment_settings={},
                        status="in_generation",
                        changelog=None,
                        published_at=None,
                    )
                )
                await session.flush()
                course.published_version_id = version_ids[1]
                await session.flush()
                session.add(
                    MemberOrm(
                        id=uuid4(),
                        created_at=now,
                        updated_at=now,
                        course_id=course_id,
                        course_version_id=version_ids[0],
                        role="student",
                        user_id=user_id,
                    )
                )
                invalid_user_id = uuid4()
                session.add(
                    MemberOrm(
                        id=uuid4(),
                        created_at=now,
                        updated_at=now,
                        course_id=course_id,
                        course_version_id=version_ids[2],
                        role="student",
                        user_id=invalid_user_id,
                    )
                )
                await session.commit()

                repo = SqlCourseRepository(session)
                statements.clear()
                teacher = await repo.find_user_courses(
                    user_id, OffsetPagination(page=1, size=10), organization_id=org_id
                )
                assert len(statements) == 2
                assert teacher.meta.total == 3 and len(teacher.items) == 3
                assert len({item.id for item in teacher.items}) == 3
                teacher_item = next(item for item in teacher.items if item.id == course_id)
                assert teacher_item.title == "v3"
                assert teacher_item.version_id == version_ids[2]
                assert teacher_item.version_status == "draft"
                assert teacher_item.published_version_id == version_ids[1]
                assert teacher_item.published_version == 2
                assert teacher_item.image_url is None
                generation_item = next(
                    item for item in teacher.items if item.id == generation_course_id
                )
                assert generation_item.version_status == "in_generation"
                assert generation_item.title == "generation" and generation_item.tags == []
                empty_item = next(item for item in teacher.items if item.id == empty_course_id)
                assert empty_item.title is None and empty_item.version is None
                assert empty_item.tags == [] and empty_item.learning_objectives == []
                statements.clear()
                page_one = await repo.find_user_courses(
                    user_id, OffsetPagination(page=1, size=1), organization_id=org_id
                )
                assert len(statements) == 2
                statements.clear()
                page_two = await repo.find_user_courses(
                    user_id, OffsetPagination(page=2, size=1), organization_id=org_id
                )
                assert len(statements) == 2
                assert page_one.meta.total == page_two.meta.total == 3
                assert len(page_one.items) == len(page_two.items) == 1
                assert page_one.items[0].id != page_two.items[0].id

                statements.clear()
                student = await repo.find_member_courses(
                    user_id, OffsetPagination(page=1, size=1), organization_id=org_id
                )
                assert student.meta.total == 1 and len(student.items) == 1
                assert student.items[0].id == course_id
                assert (
                    student.items[0].title == "v1"
                    and student.items[0].version_id == version_ids[0]
                )
                assert student.items[0].version_status == "archived"
                assert len(statements) == 2
                statements.clear()
                invalid_student = await repo.find_member_courses(
                    invalid_user_id, OffsetPagination(page=1, size=1), organization_id=org_id
                )
                assert len(statements) == 2
                assert invalid_student.meta.total == 0 and invalid_student.items == []
        finally:
            event.remove(engine.sync_engine, "before_cursor_execute", record)
            if created:
                async with engine.begin() as connection:
                    await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            await engine.dispose()

    asyncio.run(run())
