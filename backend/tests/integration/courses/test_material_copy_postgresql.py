"""Opt-in PostgreSQL persistence checks for course material copying 09A/09B."""

from typing import cast

import asyncio
import os
from uuid import uuid4

import pytest
from ddf.infra.database.sqlalchemy.base import Base
from sqlalchemy import Table, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.courses.application.catalog.dtos.lesson import CopyLessonDTO
from src.courses.application.catalog.dtos.module import CopyModuleDTO
from src.courses.domain.assessment.enums import AssignmentStatus, UnitType
from src.courses.infra.assessment.database.models import AssignmentOrm, AssignmentVersionOrm
from src.courses.infra.catalog.database.models import (
    CourseOrm,
    CourseVersionOrm,
    LessonOrm,
    ModuleOrm,
)
from src.courses.infra.catalog.database.repos.lesson import SqlLessonRepository
from src.courses.infra.catalog.database.repos.module import SqlModuleRepository

DATABASE_URL = os.environ.get("COURSE_VERSIONING_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set COURSE_VERSIONING_TEST_DATABASE_URL to an isolated PostgreSQL *_test database",
)


def test_lesson_and_module_copy_persist_independent_graph_on_isolated_postgresql():
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")

    async def run(database_url: str) -> None:
        url = make_url(database_url)
        if not url.database or not url.database.endswith("_test"):
            raise AssertionError("Refusing database URL unless the database name ends in _test")
        if not url.drivername.startswith("postgresql+"):
            raise AssertionError("Expected an async PostgreSQL driver")

        schema = f"course_material_copy_{uuid4().hex}"
        engine = create_async_engine(database_url)
        isolated = engine.execution_options(schema_translate_map={None: schema})
        created = False
        tables = cast(
            list[Table],
            [
                CourseOrm.__table__,
                CourseVersionOrm.__table__,
                ModuleOrm.__table__,
                LessonOrm.__table__,
                AssignmentOrm.__table__,
                AssignmentVersionOrm.__table__,
            ],
        )
        try:
            async with engine.begin() as conn:
                await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
            created = True
            async with isolated.begin() as conn:
                await conn.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))

            factory = async_sessionmaker(isolated, expire_on_commit=False)
            async with factory() as session:
                course_id, source_version_id, target_version_id = uuid4(), uuid4(), uuid4()
                source_module_id, source_lesson_id = uuid4(), uuid4()
                course = CourseOrm(
                    id=course_id,
                    creator_id=uuid4(),
                    organization_id=uuid4(),
                    visibility="private",
                    enrollment_mode="open",
                )
                source_version = CourseVersionOrm(
                    id=source_version_id,
                    course_id=course_id,
                    version=1,
                    title="source",
                    description="desc",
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
                target_version = CourseVersionOrm(
                    id=target_version_id,
                    course_id=course_id,
                    version=2,
                    title="target",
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
                source_module = ModuleOrm(
                    id=source_module_id,
                    course_version_id=source_version_id,
                    title="module",
                    description="desc",
                    rank="a",
                    learning_objectives=[{"deep": [1]}],
                )
                source_lesson = LessonOrm(
                    id=source_lesson_id,
                    module_id=source_module_id,
                    title="lesson",
                    description="desc",
                    rank="a",
                    learning_objectives=[{"goal": [2]}],
                    estimated_time_minutes=10,
                    content_blocks=[{"nested": {"image_id": "permanent-id", "values": [3]}}],
                )
                assignments = [
                    AssignmentOrm(
                        id=uuid4(),
                        course_version_id=source_version_id,
                        type="practice",
                        source="teacher",
                        status=AssignmentStatus.PUBLISHED.value,
                        unit_type=unit_type,
                        unit_id=unit_id,
                    )
                    for unit_type, unit_id in (
                        (UnitType.COURSE.value, course_id),
                        (UnitType.MODULE.value, source_module_id),
                        (UnitType.LESSON.value, source_lesson_id),
                    )
                ]
                session.add_all(
                    [course, source_version, target_version, source_module, source_lesson]
                )
                await session.flush()
                session.add_all(assignments)
                await session.flush()
                source_revisions = [
                    AssignmentVersionOrm(
                        id=uuid4(),
                        assignment_id=assignment.id,
                        version=revision_number,
                        title=f"revision {revision_number}",
                        description="desc",
                        content={"nested": [revision_number]},
                        rules={"rule": {"values": [revision_number]}},
                    )
                    for assignment in assignments
                    for revision_number in (1, 2)
                ]
                session.add_all(source_revisions)
                await session.flush()

                await session.scalar(
                    select(CourseOrm.id).where(CourseOrm.id == course_id).with_for_update()
                )
                await session.scalar(
                    select(CourseVersionOrm.id)
                    .where(CourseVersionOrm.id == target_version_id)
                    .with_for_update()
                )
                module_repo = SqlModuleRepository(session)
                copied_module = await module_repo.copy_to_draft(
                    source_module_id,
                    target_version_id,
                    dto=CopyModuleDTO(source_module_id=source_module_id),
                    copy_content=True,
                    copy_assignments=True,
                )
                await session.commit()

                copied_lessons = list(
                    (
                        await session.scalars(
                            select(LessonOrm).where(LessonOrm.module_id == copied_module.id)
                        )
                    ).all()
                )
                assert len(copied_lessons) == 1
                assert copied_module.id != source_module_id
                assert copied_lessons[0].id != source_lesson_id
                assert copied_lessons[0].rank == source_lesson.rank
                assert copied_lessons[0].content_blocks == source_lesson.content_blocks

                await session.scalar(
                    select(CourseOrm.id).where(CourseOrm.id == course_id).with_for_update()
                )
                await session.scalar(
                    select(CourseVersionOrm.id)
                    .where(CourseVersionOrm.id == target_version_id)
                    .with_for_update()
                )
                lesson_repo = SqlLessonRepository(session)
                copied_lesson = await lesson_repo.copy_to_draft(
                    source_lesson_id,
                    copied_module.id,
                    target_version_id,
                    position=CopyLessonDTO(
                        source_lesson_id=source_lesson_id,
                        target_module_id=copied_module.id,
                    ).position,
                    copy_content=False,
                    copy_assignments=True,
                )
                repeated_lesson = await lesson_repo.copy_to_draft(
                    source_lesson_id,
                    copied_module.id,
                    target_version_id,
                    position=CopyLessonDTO(
                        source_lesson_id=source_lesson_id,
                        target_module_id=copied_module.id,
                    ).position,
                    copy_content=False,
                    copy_assignments=True,
                )
                repeated_module = await module_repo.copy_to_draft(
                    source_module_id,
                    target_version_id,
                    dto=CopyModuleDTO(source_module_id=source_module_id),
                    copy_content=False,
                    copy_assignments=True,
                )
                await session.commit()

                assert copied_lesson.id != source_lesson_id
                assert copied_lesson.id != copied_lessons[0].id
                assert repeated_lesson.id not in {copied_lesson.id, copied_lessons[0].id}
                assert copied_lesson.content_blocks == []
                assert repeated_module.id != copied_module.id
                target_assignments = list(
                    (
                        await session.scalars(
                            select(AssignmentOrm).where(
                                AssignmentOrm.course_version_id == target_version_id
                            )
                        )
                    ).all()
                )
                assert len(target_assignments) == 6
                assert all(item.unit_type != UnitType.COURSE.value for item in target_assignments)
                copied_lesson_assignment_ids = {
                    item.unit_id
                    for item in target_assignments
                    if item.unit_type == UnitType.LESSON.value
                }
                assert {copied_lesson.id, repeated_lesson.id} <= copied_lesson_assignment_ids
                copied_versions = list(
                    (
                        await session.scalars(
                            select(AssignmentVersionOrm).where(
                                AssignmentVersionOrm.assignment_id.in_(
                                    [item.id for item in target_assignments]
                                )
                            )
                        )
                    ).all()
                )
                assert len(copied_versions) == 6
                assert {item.version for item in copied_versions} == {1}
                copied_versions[0].content["nested"].append(99)
                original = await session.scalar(
                    select(AssignmentVersionOrm).where(
                        AssignmentVersionOrm.assignment_id == assignments[1].id,
                        AssignmentVersionOrm.version == 2,
                    )
                )
                assert original is not None
                assert original.content == {"nested": [2]}
                assert (
                    await session.scalar(
                        select(AssignmentOrm.id).where(
                            AssignmentOrm.course_version_id == source_version_id,
                            AssignmentOrm.unit_type == UnitType.COURSE.value,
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
