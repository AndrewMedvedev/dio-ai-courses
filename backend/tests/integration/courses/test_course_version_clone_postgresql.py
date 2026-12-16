"""Opt-in PostgreSQL checks for full course-program cloning."""

import asyncio
import os
from uuid import uuid4

import pytest
from ddf.infra.database.sqlalchemy.base import Base
from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.courses.domain.assessment.enums import UnitType
from src.courses.infra.assessment.database.models import AssignmentOrm, AssignmentVersionOrm
from src.courses.infra.catalog.database.models import (
    CourseOrm,
    CourseVersionOrm,
    LessonOrm,
    ModuleOrm,
)
from src.courses.infra.catalog.database.repos.version import SqlCourseVersionRepository

DATABASE_URL = os.environ.get("COURSE_VERSIONING_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set COURSE_VERSIONING_TEST_DATABASE_URL to an explicitly isolated PostgreSQL test database",
)


def test_clone_persists_independent_program_graph_on_isolated_postgresql():
    async def run(database_url: str) -> None:
        url = make_url(database_url)
        if not url.database or not url.database.endswith("_test"):
            raise AssertionError("Refusing database URL unless the database name ends in _test")
        if not url.drivername.startswith("postgresql+"):
            raise AssertionError("Expected an async PostgreSQL driver")

        schema = f"course_clone_{uuid4().hex}"
        engine = create_async_engine(database_url)
        isolated = engine.execution_options(schema_translate_map={None: schema})
        created = False
        tables = [
            CourseOrm.__table__,
            CourseVersionOrm.__table__,
            ModuleOrm.__table__,
            LessonOrm.__table__,
            AssignmentOrm.__table__,
            AssignmentVersionOrm.__table__,
        ]
        try:
            async with engine.begin() as conn:
                await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
            created = True
            async with isolated.begin() as conn:
                await conn.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))

            factory = async_sessionmaker(isolated, expire_on_commit=False)
            async with factory() as session:
                course_id, source_id, target_id = uuid4(), uuid4(), uuid4()
                module_id, lesson_id = uuid4(), uuid4()
                course = CourseOrm(
                    id=course_id,
                    creator_id=uuid4(),
                    organization_id=uuid4(),
                    visibility="private",
                    enrollment_mode="open",
                )
                source = CourseVersionOrm(
                    id=source_id,
                    course_id=course_id,
                    version=1,
                    title="source",
                    description="desc",
                    difficulty="beginner",
                    tags=[],
                    image_url=None,
                    learning_objectives=[{"objective": {"nested": [1]}}],
                    course_settings={"nested": {"values": [1]}},
                    assignment_settings={},
                    status="published",
                    changelog="old",
                    published_at=None,
                )
                module = ModuleOrm(
                    id=module_id,
                    course_version_id=source_id,
                    title="module",
                    description="desc",
                    rank="a",
                    learning_objectives=[{"nested": [2]}],
                )
                lesson = LessonOrm(
                    id=lesson_id,
                    module_id=module_id,
                    title="lesson",
                    description="desc",
                    rank="a",
                    learning_objectives=[],
                    estimated_time_minutes=5,
                    content_blocks=[{"nested": [3]}],
                )
                assignments = [
                    AssignmentOrm(
                        id=uuid4(),
                        course_version_id=source_id,
                        type="test",
                        source="teacher",
                        status="published",
                        unit_type=unit_type,
                        unit_id=unit_id,
                    )
                    for unit_type, unit_id in (
                        (UnitType.COURSE.value, course_id),
                        (UnitType.MODULE.value, module_id),
                        (UnitType.LESSON.value, lesson_id),
                    )
                ]
                session.add_all([course, source, module, lesson])
                await session.flush()
                session.add_all(assignments)
                await session.flush()
                session.add_all(
                    [
                        AssignmentVersionOrm(
                            id=uuid4(),
                            assignment_id=assignment.id,
                            version=version,
                            title=f"revision {version}",
                            description="desc",
                            content={"nested": [version]},
                            rules={"rule": {"nested": [version]}},
                        )
                        for assignment in assignments
                        for version in (1, 2)
                    ]
                )
                await session.flush()
                target = CourseVersionOrm(
                    id=target_id,
                    course_id=course_id,
                    version=2,
                    title="copy",
                    description="desc",
                    difficulty="beginner",
                    tags=[],
                    image_url=None,
                    learning_objectives=[],
                    course_settings={},
                    assignment_settings={},
                    status="draft",
                    changelog=None,
                    published_at=None,
                )
                session.add(target)
                await session.flush()
                repo = object.__new__(SqlCourseVersionRepository)
                repo._session = session
                await repo.clone_structure(
                    source_id,
                    target_id,
                    copy_modules=True,
                    copy_lessons=True,
                    copy_content=True,
                    copy_assignments=True,
                )
                await session.commit()

                copied_modules = list(
                    (
                        await session.scalars(
                            select(ModuleOrm).where(ModuleOrm.course_version_id == target_id)
                        )
                    ).all()
                )
                copied_lessons = list(
                    (
                        await session.scalars(
                            select(LessonOrm).where(LessonOrm.module_id == copied_modules[0].id)
                        )
                    ).all()
                )
                copied_assignments = list(
                    (
                        await session.scalars(
                            select(AssignmentOrm).where(
                                AssignmentOrm.course_version_id == target_id
                            )
                        )
                    ).all()
                )
                copied_revisions = list(
                    (
                        await session.scalars(
                            select(AssignmentVersionOrm).where(
                                AssignmentVersionOrm.assignment_id.in_(
                                    [a.id for a in copied_assignments]
                                )
                            )
                        )
                    ).all()
                )
                assert copied_modules[0].id != module_id
                assert copied_lessons[0].id != lesson_id
                assert copied_lessons[0].module_id == copied_modules[0].id
                assert copied_lessons[0].content_blocks == [{"nested": [3]}]
                assert {a.unit_type for a in copied_assignments} == {
                    UnitType.COURSE.value,
                    UnitType.MODULE.value,
                    UnitType.LESSON.value,
                }
                assert len(copied_revisions) == 3
                assert {v.version for v in copied_revisions} == {1}
                copied_revisions[0].content["nested"].append(99)
                original_revision = await session.scalar(
                    select(AssignmentVersionOrm).where(
                        AssignmentVersionOrm.assignment_id == assignments[0].id,
                        AssignmentVersionOrm.version == 2,
                    )
                )
                assert original_revision.content == {"nested": [2]}
                assert (
                    await session.scalar(
                        select(AssignmentOrm.id).where(
                            AssignmentOrm.course_version_id == source_id
                        )
                    )
                    is not None
                )
        finally:
            try:
                if created:
                    async with engine.begin() as conn:
                        await conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            finally:
                await engine.dispose()

    asyncio.run(run(DATABASE_URL))
