"""Opt-in PostgreSQL checks isolated to a randomly named disposable schema."""

import asyncio
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from ddf.infra.database.sqlalchemy.base import Base
from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.infra.catalog.database.models import (
    CourseOrm,
    CourseVersionOrm,
    LessonOrm,
    ModuleOrm,
)
from src.courses.infra.catalog.database.repos.lesson import SqlLessonRepository
from src.courses.infra.catalog.database.repos.module import SqlModuleRepository
from src.courses.infra.catalog.database.repos.version import SqlCourseVersionRepository
from src.courses.infra.enrollment.database.models import MemberOrm
from src.courses.infra.enrollment.database.repos.member import SqlMemberRepository

DATABASE_URL = os.environ.get("COURSE_VERSIONING_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set COURSE_VERSIONING_TEST_DATABASE_URL to an explicitly isolated PostgreSQL test database",
)


async def _check_database_constraints(database_url: str) -> None:
    url = make_url(database_url)
    if not url.database or not url.database.endswith("_test"):
        raise AssertionError("Refusing database URL unless the database name ends with _test")
    if not url.drivername.startswith("postgresql+"):
        raise AssertionError(
            "COURSE_VERSIONING_TEST_DATABASE_URL must use a PostgreSQL async driver"
        )

    schema_name = f"course_versioning_{uuid4().hex}"
    engine = create_async_engine(database_url)
    isolated_engine = engine.execution_options(schema_translate_map={None: schema_name})
    schema_created = False
    tables = [
        CourseOrm.__table__,
        CourseVersionOrm.__table__,
        ModuleOrm.__table__,
        LessonOrm.__table__,
        MemberOrm.__table__,
    ]

    async def cleanup() -> None:
        try:
            if schema_created:
                async with engine.begin() as connection:
                    await connection.execute(text(f'DROP SCHEMA "{schema_name}" CASCADE'))
        finally:
            await engine.dispose()

    try:
        async with engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema_name}"'))
        schema_created = True
        async with isolated_engine.begin() as connection:
            await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))

        factory = async_sessionmaker(isolated_engine, expire_on_commit=False)
        async with factory() as session:
            now = datetime.now(UTC)
            course_id = uuid4()
            other_course_id = uuid4()
            session.add_all(
                [
                    CourseOrm(
                        id=course_id,
                        creator_id=uuid4(),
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

            def version(number: int, status: str, *, deleted_at=None, course=course_id):
                return CourseVersionOrm(
                    id=uuid4(),
                    created_at=now,
                    updated_at=now,
                    deleted_at=deleted_at,
                    course_id=course,
                    version=number,
                    title="v",
                    description="d",
                    difficulty="beginner",
                    tags=[],
                    image_url=None,
                    learning_objectives=[],
                    course_settings={},
                    assignment_settings={},
                    status=status,
                    changelog=None,
                    published_at=None,
                )

            session.add_all(
                [
                    version(1, CourseVersionStatus.ARCHIVED.value),
                    version(2, CourseVersionStatus.PUBLISHED.value),
                    version(3, CourseVersionStatus.DRAFT.value, deleted_at=now),
                ]
            )
            await session.flush()
            repository = object.__new__(SqlCourseVersionRepository)
            repository._session = session
            assert await repository.next_number(course_id) == 4
            session.add(version(4, CourseVersionStatus.DRAFT.value))
            await session.flush()

            async with session.begin_nested():
                session.add(version(5, CourseVersionStatus.IN_GENERATION.value))
                with pytest.raises(IntegrityError):
                    await session.flush()

            async with session.begin_nested():
                session.add(version(4, CourseVersionStatus.ARCHIVED.value))
                with pytest.raises(IntegrityError):
                    await session.flush()

            foreign_version = version(
                1, CourseVersionStatus.ARCHIVED.value, course=other_course_id
            )
            session.add(foreign_version)
            await session.flush()
            async with session.begin_nested():
                session.add(
                    MemberOrm(
                        id=uuid4(),
                        course_id=course_id,
                        course_version_id=foreign_version.id,
                        role="student",
                        user_id=uuid4(),
                    )
                )
                with pytest.raises(IntegrityError):
                    await session.flush()
            # Access-path filters: archived is valid for an enrolled student, while
            # deleted membership/version/material/parent rows are not.
            archived = await session.scalar(
                select(CourseVersionOrm).where(
                    CourseVersionOrm.course_id == course_id,
                    CourseVersionOrm.version == 1,
                )
            )
            assert archived is not None
            published = await session.scalar(
                select(CourseVersionOrm).where(
                    CourseVersionOrm.course_id == course_id,
                    CourseVersionOrm.version == 2,
                )
            )
            assert published is not None
            member_id, user_id = uuid4(), uuid4()
            active_member = MemberOrm(
                id=member_id,
                course_id=course_id,
                course_version_id=archived.id,
                role="student",
                user_id=user_id,
            )
            session.add(active_member)
            module = ModuleOrm(
                id=uuid4(),
                course_version_id=archived.id,
                title="module",
                description="",
                rank="a",
                learning_objectives=[],
            )
            session.add(module)
            await session.flush()
            lesson = LessonOrm(
                id=uuid4(),
                module_id=module.id,
                title="lesson",
                description="",
                rank="a",
                learning_objectives=[],
                content_blocks=[],
            )
            session.add(lesson)
            published_module = ModuleOrm(
                id=uuid4(),
                course_version_id=published.id,
                title="published module",
                description="",
                rank="a",
                learning_objectives=[],
            )
            session.add(published_module)
            await session.flush()
            published_lesson = LessonOrm(
                id=uuid4(),
                module_id=published_module.id,
                title="published lesson",
                description="",
                rank="a",
                learning_objectives=[],
                content_blocks=[],
            )
            session.add(published_lesson)
            await session.flush()

            member_repo = object.__new__(SqlMemberRepository)
            member_repo._session = session
            course_model = await session.get(CourseOrm, course_id)
            assert course_model is not None
            course_creator_id = course_model.creator_id
            course_model.archived_at = now
            await session.flush()
            pinned_member = await member_repo.read_active_student_for_course(user_id, course_id)
            assert pinned_member is not None
            assert pinned_member.course_version_id == archived.id
            assert pinned_member.course_version_id != published.id
            assert await member_repo.read_active_student_for_course(uuid4(), course_id) is None
            teacher_user = uuid4()
            session.add(
                MemberOrm(
                    id=uuid4(),
                    course_id=course_id,
                    course_version_id=None,
                    role="teacher",
                    user_id=teacher_user,
                )
            )
            await session.flush()
            assert (
                await member_repo.read_active_student_for_course(teacher_user, course_id) is None
            )
            course_model.archived_at = None

            draft_version = await session.scalar(
                select(CourseVersionOrm).where(
                    CourseVersionOrm.course_id == course_id,
                    CourseVersionOrm.version == 4,
                )
            )
            deleted_version = await session.scalar(
                select(CourseVersionOrm).where(
                    CourseVersionOrm.course_id == course_id,
                    CourseVersionOrm.version == 3,
                )
            )
            assert draft_version is not None and deleted_version is not None
            for invalid_version in (draft_version, deleted_version):
                invalid_user = uuid4()
                session.add(
                    MemberOrm(
                        id=uuid4(),
                        course_id=course_id,
                        course_version_id=invalid_version.id,
                        role="student",
                        user_id=invalid_user,
                    )
                )
                await session.flush()
                assert (
                    await member_repo.read_active_student_for_course(invalid_user, course_id)
                    is None
                )

            draft_version.status = CourseVersionStatus.IN_GENERATION.value
            in_generation_user = uuid4()
            session.add(
                MemberOrm(
                    id=uuid4(),
                    course_id=course_id,
                    course_version_id=draft_version.id,
                    role="student",
                    user_id=in_generation_user,
                )
            )
            await session.flush()
            assert (
                await member_repo.read_active_student_for_course(in_generation_user, course_id)
                is None
            )
            draft_version.status = CourseVersionStatus.DRAFT.value

            active_member.deleted_at = now
            await session.flush()
            assert await member_repo.read_active_student_for_course(user_id, course_id) is None
            active_member.deleted_at = None
            await session.flush()

            lesson_repo = object.__new__(SqlLessonRepository)
            lesson_repo._session = session
            module_repo = object.__new__(SqlModuleRepository)
            module_repo._session = session
            assert await lesson_repo.read_course_ownership(lesson.id) == (
                course_id,
                course_creator_id,
                archived.id,
            )
            assert await module_repo.read_course_ownership(module.id) == (
                course_id,
                course_creator_id,
                archived.id,
            )
            published_lesson_ownership = await lesson_repo.read_course_ownership(
                published_lesson.id
            )
            assert published_lesson_ownership is not None
            assert published_lesson_ownership[2] == published.id
            assert pinned_member is not None
            assert pinned_member.course_version_id != published_lesson_ownership[2]
            assert (
                await lesson_repo.read_course_organization_id(lesson.id)
                == course_model.organization_id
            )
            assert (
                await module_repo.read_course_organization_id(module.id)
                == course_model.organization_id
            )
            assert await member_repo.read_active_student_for_course(user_id, course_id) is not None
            lesson.deleted_at = now
            await session.flush()
            assert await lesson_repo.read_course_ownership(lesson.id) is None
            lesson.deleted_at = None
            module.deleted_at = now
            await session.flush()
            assert await lesson_repo.read_course_ownership(lesson.id) is None
            assert await module_repo.read_course_ownership(module.id) is None
            module.deleted_at = None
            archived.deleted_at = now
            await session.flush()
            assert await lesson_repo.read_course_ownership(lesson.id) is None
            assert await member_repo.read_active_student_for_course(user_id, course_id) is None
            course_model.deleted_at = now
            await session.flush()
            assert await member_repo.read_active_student_for_course(user_id, course_id) is None
            assert await lesson_repo.read_course_ownership(lesson.id) is None
            await session.rollback()
    finally:
        cleanup_task = asyncio.create_task(cleanup())
        try:
            await asyncio.shield(cleanup_task)
        except asyncio.CancelledError:
            await cleanup_task
            raise


def test_postgresql_version_constraints_and_soft_deleted_number() -> None:
    assert DATABASE_URL is not None
    asyncio.run(_check_database_constraints(DATABASE_URL))
