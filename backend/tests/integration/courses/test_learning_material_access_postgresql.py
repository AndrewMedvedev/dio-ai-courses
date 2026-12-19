"""Opt-in PostgreSQL checks for active ownership chains used by protected material reads."""

import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from ddf.infra.database.sqlalchemy.base import Base
from sqlalchemy import text, update
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.courses.infra.assessment.database.models import AssignmentOrm, AssignmentVersionOrm
from src.courses.infra.catalog.database.models import (
    CourseOrm,
    CourseVersionOrm,
    LessonOrm,
    ModuleOrm,
)
from src.courses.infra.catalog.database.repos.course import SqlCourseRepository
from src.courses.infra.catalog.database.repos.lesson import SqlLessonRepository
from src.courses.infra.catalog.database.repos.module import SqlModuleRepository
from src.courses.infra.enrollment.database.models import MemberOrm

DATABASE_URL = os.environ.get("COURSE_VERSIONING_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set COURSE_VERSIONING_TEST_DATABASE_URL to an isolated PostgreSQL *_test database",
)


def test_material_read_ownership_excludes_deleted_chain_and_preserves_archived_version() -> None:
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")

    async def run() -> None:
        url = make_url(DATABASE_URL)
        if not url.database or not url.database.endswith("_test"):
            raise AssertionError("Refusing database URL unless the database name ends in _test")
        if not url.drivername.startswith("postgresql+"):
            raise AssertionError("Expected an async PostgreSQL driver")

        schema = f"learning_access_{uuid4().hex}"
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
            course_id, version_id, module_id, lesson_id, user_id, member_id = (
                uuid4() for _ in range(6)
            )
            module_assignment_id, lesson_assignment_id = uuid4(), uuid4()
            async with async_sessionmaker(isolated, expire_on_commit=False)() as session:
                session.add(
                    CourseOrm(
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
                )
                session.add(
                    CourseVersionOrm(
                        id=version_id,
                        created_at=now,
                        updated_at=now,
                        course_id=course_id,
                        version=1,
                        title="Pinned archive",
                        description="",
                        difficulty="beginner",
                        tags=[],
                        image_url=None,
                        learning_objectives=[],
                        course_settings={},
                        assignment_settings={},
                        status="archived",
                        changelog=None,
                        published_at=now,
                    )
                )
                session.add(
                    ModuleOrm(
                        id=module_id,
                        created_at=now,
                        updated_at=now,
                        course_version_id=version_id,
                        title="Module",
                        description="",
                        rank="a",
                        learning_objectives=[],
                    )
                )
                session.add(
                    MemberOrm(
                        id=member_id,
                        created_at=now,
                        updated_at=now,
                        course_id=course_id,
                        course_version_id=version_id,
                        role="student",
                        user_id=user_id,
                    )
                )
                await session.flush()
                session.add_all(
                    [
                        AssignmentOrm(
                            id=module_assignment_id,
                            created_at=now,
                            updated_at=now,
                            course_version_id=version_id,
                            type="practice",
                            source="teacher",
                            status="published",
                            unit_type="module",
                            unit_id=module_id,
                        ),
                        AssignmentOrm(
                            id=lesson_assignment_id,
                            created_at=now,
                            updated_at=now,
                            course_version_id=version_id,
                            type="practice",
                            source="teacher",
                            status="published",
                            unit_type="lesson",
                            unit_id=lesson_id,
                        ),
                    ]
                )
                session.add_all(
                    [
                        AssignmentVersionOrm(
                            id=uuid4(),
                            created_at=now,
                            updated_at=now,
                            assignment_id=module_assignment_id,
                            version=1,
                            title="Module practice",
                            description="",
                            content={},
                            rules={},
                        ),
                        AssignmentVersionOrm(
                            id=uuid4(),
                            created_at=now,
                            updated_at=now,
                            assignment_id=lesson_assignment_id,
                            version=1,
                            title="Lesson practice",
                            description="",
                            content={},
                            rules={},
                        ),
                    ]
                )
                session.add(
                    LessonOrm(
                        id=lesson_id,
                        created_at=now,
                        updated_at=now,
                        module_id=module_id,
                        title="Lesson",
                        description="",
                        rank="a",
                        learning_objectives=[],
                        estimated_time_minutes=None,
                        content_blocks=[{"type": "text"}],
                    )
                )
                await session.commit()

                course_repo = SqlCourseRepository(session)
                module_repo, lesson_repo = (
                    SqlModuleRepository(session),
                    SqlLessonRepository(session),
                )
                assert (await module_repo.read_course_ownership(module_id))[2] == version_id
                assert (await lesson_repo.read_course_ownership(lesson_id))[2] == version_id
                assert await module_repo.get_by_id_basic_info(module_id) is not None
                assert await lesson_repo.get_content_blocks_by_id(lesson_id) == [{"type": "text"}]
                program = await course_repo.get_student_learning_program(
                    member_id=member_id,
                    user_id=user_id,
                    course_id=course_id,
                    course_version_id=version_id,
                )
                assert program is not None and program.version == 1
                structure = await module_repo.select_learning_structure_by_version(version_id)
                assert [item.value for item in structure[0].assignment_types] == ["practice"]
                assert [item.value for item in structure[0].lessons[0].assignment_types] == [
                    "practice"
                ]

                await session.execute(
                    update(ModuleOrm).where(ModuleOrm.id == module_id).values(deleted_at=now)
                )
                await session.commit()
                assert await lesson_repo.read_course_ownership(lesson_id) is None
                assert await lesson_repo.get_by_id_basic_info(lesson_id) is None
                assert await lesson_repo.get_content_blocks_by_id(lesson_id) is None
        finally:
            if created:
                async with engine.begin() as connection:
                    await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            await engine.dispose()

    import asyncio

    asyncio.run(run())
