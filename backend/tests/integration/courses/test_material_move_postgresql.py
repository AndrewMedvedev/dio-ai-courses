"""Opt-in PostgreSQL checks for material move ownership and rank queries."""

import asyncio
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from ddf.application.exceptions import NotFoundError
from ddf.infra.database.sqlalchemy.base import Base
from sqlalchemy import select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.courses.application.catalog.dtos.lesson import CopyLessonDTO
from src.courses.application.catalog.dtos.module import CopyModuleDTO
from src.courses.application.catalog.dtos.position import RelativePosition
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
    reason="Set COURSE_VERSIONING_TEST_DATABASE_URL to an explicitly isolated PostgreSQL test database",
)


async def _check_move_queries(database_url: str) -> None:
    url = make_url(database_url)
    if not url.database or not url.database.endswith("_test"):
        raise AssertionError("Refusing database URL unless the database name ends with _test")
    if not url.drivername.startswith("postgresql+"):
        raise AssertionError(
            "COURSE_VERSIONING_TEST_DATABASE_URL must use PostgreSQL async driver"
        )

    schema = f"course_move_{uuid4().hex}"
    engine = create_async_engine(database_url)
    isolated = engine.execution_options(schema_translate_map={None: schema})
    created = False
    try:
        async with engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        created = True
        tables = [
            CourseOrm.__table__,
            CourseVersionOrm.__table__,
            ModuleOrm.__table__,
            LessonOrm.__table__,
        ]
        async with isolated.begin() as connection:
            await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))

        factory = async_sessionmaker(isolated, expire_on_commit=False)
        async with factory() as session:
            now = datetime.now(UTC)
            course_id, draft_id, other_course_id, other_version_id = (uuid4() for _ in range(4))
            owner_id = uuid4()
            session.add_all(
                [
                    CourseOrm(
                        id=course_id,
                        creator_id=owner_id,
                        organization_id=uuid4(),
                        visibility="private",
                        enrollment_mode="open",
                    ),
                    CourseOrm(
                        id=other_course_id,
                        creator_id=uuid4(),
                        organization_id=uuid4(),
                        visibility="private",
                        enrollment_mode="open",
                    ),
                ]
            )
            await session.flush()

            def version(ident, parent, number):
                return CourseVersionOrm(
                    id=ident,
                    created_at=now,
                    updated_at=now,
                    course_id=parent,
                    version=number,
                    title="v",
                    description="",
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

            session.add_all(
                [version(draft_id, course_id, 1), version(other_version_id, other_course_id, 1)]
            )
            await session.flush()
            source_module, target_module, foreign_module = (uuid4() for _ in range(3))
            session.add_all(
                [
                    ModuleOrm(
                        id=source_module,
                        course_version_id=draft_id,
                        title="source",
                        description="",
                        rank="a",
                        learning_objectives=[],
                    ),
                    ModuleOrm(
                        id=target_module,
                        course_version_id=draft_id,
                        title="target",
                        description="",
                        rank="b",
                        learning_objectives=[],
                    ),
                    ModuleOrm(
                        id=foreign_module,
                        course_version_id=other_version_id,
                        title="foreign",
                        description="",
                        rank="a",
                        learning_objectives=[],
                    ),
                ]
            )
            await session.flush()
            first, deleted, last = uuid4(), uuid4(), uuid4()
            session.add_all(
                [
                    LessonOrm(
                        id=first,
                        module_id=source_module,
                        title="first",
                        description="",
                        rank="a",
                        learning_objectives=[],
                        content_blocks=[],
                    ),
                    LessonOrm(
                        id=deleted,
                        module_id=target_module,
                        title="deleted",
                        description="",
                        rank="b",
                        learning_objectives=[],
                        content_blocks=[],
                        deleted_at=now,
                    ),
                    LessonOrm(
                        id=last,
                        module_id=target_module,
                        title="last",
                        description="",
                        rank="c",
                        learning_objectives=[],
                        content_blocks=[],
                    ),
                ]
            )
            await session.flush()
            isolated_empty_module = uuid4()
            session.add(
                ModuleOrm(
                    id=isolated_empty_module,
                    course_version_id=draft_id,
                    title="deleted-only parent",
                    description="",
                    rank="z",
                    learning_objectives=[],
                )
            )
            deleted_only_lesson = LessonOrm(
                id=uuid4(),
                module_id=isolated_empty_module,
                title="deleted only",
                description="",
                rank="V",
                learning_objectives=[],
                content_blocks=[],
                deleted_at=now,
            )

            deleted_only_module = ModuleOrm(
                id=uuid4(),
                course_version_id=other_version_id,
                title="deleted only",
                description="",
                rank="V",
                learning_objectives=[],
                deleted_at=now,
            )
            session.add_all([deleted_only_lesson, deleted_only_module])
            await session.flush()
            lesson_repo, module_repo = SqlLessonRepository(session), SqlModuleRepository(session)
            assert await lesson_repo.read_course_ownership(first) == (
                course_id,
                owner_id,
                draft_id,
            )
            assert await module_repo.read_course_ownership(foreign_module) == (
                other_course_id,
                (await session.get(CourseOrm, other_course_id)).creator_id,
                other_version_id,
            )
            assert await lesson_repo.read_course_ownership(deleted) is None
            foreign_row = await session.get(ModuleOrm, foreign_module)
            assert foreign_row is not None
            await session.delete(foreign_row)
            await session.flush()
            assert await lesson_repo.find_rank_bounds(isolated_empty_module) == ("V", None)
            assert await module_repo.find_rank_bounds(other_version_id) == ("V", None)
            copied_lesson = await lesson_repo.copy_to_draft(
                first,
                isolated_empty_module,
                draft_id,
                position=RelativePosition(),
                copy_content=True,
                copy_assignments=False,
            )
            await session.execute(
                update(CourseVersionOrm)
                .where(CourseVersionOrm.id == draft_id)
                .values(status="archived")
            )
            copied_module = await module_repo.copy_to_draft(
                source_module,
                other_version_id,
                dto=CopyModuleDTO(source_module_id=source_module, copy_assignments=False),
                copy_content=True,
                copy_assignments=False,
            )
            await session.flush()
            assert copied_lesson.rank != "V"
            assert copied_module.rank != "V"
            await session.commit()
            assert await lesson_repo.find_rank_bounds(isolated_empty_module) == (
                copied_lesson.rank,
                None,
            )
            assert await module_repo.find_rank_bounds(other_version_id) == (
                copied_module.rank,
                None,
            )
            assert await module_repo.read_course_ownership(deleted_only_module.id) is None
            assert await lesson_repo.read_course_ownership(deleted_only_lesson.id) is None
            module_ranks = list(
                await session.scalars(
                    select(ModuleOrm.rank).where(ModuleOrm.course_version_id == other_version_id)
                )
            )
            lesson_ranks = list(
                await session.scalars(
                    select(LessonOrm.rank).where(LessonOrm.module_id == isolated_empty_module)
                )
            )
            assert len(module_ranks) == len(set(module_ranks))
            assert len(lesson_ranks) == len(set(lesson_ranks))
            assert await lesson_repo.find_rank_bounds(target_module) == ("c", None)
            assert await lesson_repo.find_rank_bounds(target_module, before_id=last) == ("b", "c")
            assert await module_repo.find_rank_bounds(draft_id, before_id=target_module) == (
                "a",
                "b",
            )
            with pytest.raises(NotFoundError):
                await lesson_repo.find_rank_bounds(target_module, before_id=first)
            await lesson_repo.lock_modules({source_module, target_module})
            await session.rollback()
    finally:
        try:
            if created:
                async with engine.begin() as connection:
                    await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        finally:
            await engine.dispose()


def test_material_move_queries_on_isolated_postgresql() -> None:
    assert DATABASE_URL is not None
    asyncio.run(_check_move_queries(DATABASE_URL))
