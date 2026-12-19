"""Opt-in PostgreSQL checks for material deletion dependency queries."""

import asyncio
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from ddf.infra.database.sqlalchemy.base import Base
from sqlalchemy import select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.courses.domain.assessment.enums import (
    AssignmentSource,
    AssignmentStatus,
    AssignmentType,
    UnitType,
)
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
from src.courses.infra.catalog.database.repos.lesson import SqlLessonRepository
from src.courses.infra.catalog.database.repos.module import SqlModuleRepository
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


async def _check_material_dependencies(database_url: str) -> None:
    url = make_url(database_url)
    if not url.database or not url.database.endswith("_test"):
        raise AssertionError("Refusing database URL unless the database name ends with _test")
    if not url.drivername.startswith("postgresql+"):
        raise AssertionError(
            "COURSE_VERSIONING_TEST_DATABASE_URL must use a PostgreSQL async driver"
        )

    schema = f"course_materials_{uuid4().hex}"
    engine = create_async_engine(database_url)
    isolated_engine = engine.execution_options(schema_translate_map={None: schema})
    schema_created = False
    tables = [
        CourseOrm.__table__,
        CourseVersionOrm.__table__,
        MemberOrm.__table__,
        ModuleOrm.__table__,
        LessonOrm.__table__,
        AssignmentOrm.__table__,
        AssignmentVersionOrm.__table__,
        AssignmentAttemptOrm.__table__,
        AssignmentEvaluationOrm.__table__,
        CourseProgressOrm.__table__,
        ModuleProgressOrm.__table__,
        LessonProgressOrm.__table__,
        LessonTheorySessionOrm.__table__,
    ]

    async def cleanup() -> None:
        try:
            if schema_created:
                async with engine.begin() as connection:
                    await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        finally:
            await engine.dispose()

    try:
        async with engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        schema_created = True
        async with isolated_engine.begin() as connection:
            await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))

        factory = async_sessionmaker(isolated_engine, expire_on_commit=False)
        async with factory() as session:
            now = datetime.now(UTC)
            course_id, version_id, module_id = uuid4(), uuid4(), uuid4()
            lesson_ids = [uuid4(), uuid4(), uuid4(), uuid4()]
            session.add(
                CourseOrm(
                    id=course_id,
                    creator_id=uuid4(),
                    organization_id=uuid4(),
                    visibility="private",
                    enrollment_mode="open",
                )
            )
            await session.flush()
            session.add(
                CourseVersionOrm(
                    id=version_id,
                    course_id=course_id,
                    version=1,
                    title="Draft",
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
            )
            await session.flush()
            session.add(
                ModuleOrm(
                    id=module_id,
                    course_version_id=version_id,
                    title="Module",
                    description="",
                    rank="a",
                    learning_objectives=[],
                )
            )
            session.add_all(
                [
                    LessonOrm(
                        id=lesson_id,
                        module_id=module_id,
                        title=f"Lesson {index}",
                        description="",
                        rank=chr(97 + index),
                        learning_objectives=[],
                        estimated_time_minutes=None,
                        content_blocks=[],
                    )
                    for index, lesson_id in enumerate(lesson_ids)
                ]
            )
            await session.flush()

            for lesson_id, status in zip(
                lesson_ids[:3],
                (AssignmentStatus.DRAFT, AssignmentStatus.PUBLISHED, AssignmentStatus.ARCHIVED),
                strict=True,
            ):
                session.add(
                    AssignmentOrm(
                        id=uuid4(),
                        course_version_id=version_id,
                        type=AssignmentType.PRACTICE.value,
                        source=AssignmentSource.TEACHER.value,
                        status=status.value,
                        unit_type=UnitType.LESSON.value,
                        unit_id=lesson_id,
                    )
                )
            await session.flush()

            lesson_repo = SqlLessonRepository(session)
            module_repo = SqlModuleRepository(session)
            for lesson_id in lesson_ids[:3]:
                assert await lesson_repo.has_delete_dependencies(lesson_id)
            assert not await lesson_repo.has_delete_dependencies(lesson_ids[3])
            assert await module_repo.has_delete_dependencies(module_id)

            progress_id = uuid4()
            session.add(
                CourseProgressOrm(
                    id=progress_id,
                    member_id=uuid4(),
                    course_id=course_id,
                    progress_percent=0,
                )
            )
            await session.flush()
            session.add(
                ModuleProgressOrm(
                    id=uuid4(),
                    course_progress_id=progress_id,
                    module_id=module_id,
                )
            )
            await session.flush()
            assert await module_repo.has_delete_dependencies(module_id)

            delete_course_id = uuid4()
            delete_version_ids = [uuid4(), uuid4(), uuid4()]
            session.add(
                CourseOrm(
                    id=delete_course_id,
                    creator_id=uuid4(),
                    organization_id=uuid4(),
                    visibility="private",
                    enrollment_mode="open",
                )
            )
            await session.flush()
            for version_number, (delete_version_id, version_status) in enumerate(
                zip(delete_version_ids, ("archived", "published", "draft"), strict=True),
                start=1,
            ):
                session.add(
                    CourseVersionOrm(
                        id=delete_version_id,
                        course_id=delete_course_id,
                        version=version_number,
                        title=f"v{version_number}",
                        description="",
                        difficulty="beginner",
                        tags=[],
                        image_url=None,
                        learning_objectives=[],
                        course_settings={},
                        assignment_settings={},
                        status=version_status,
                        changelog=None,
                        published_at=None,
                    )
                )
            await session.flush()
            published_module_id, published_lesson_id = uuid4(), uuid4()
            session.add(
                ModuleOrm(
                    id=published_module_id,
                    course_version_id=delete_version_ids[1],
                    title="published module",
                    description="",
                    rank="a",
                    learning_objectives=[],
                )
            )
            session.add(
                LessonOrm(
                    id=published_lesson_id,
                    module_id=published_module_id,
                    title="published lesson",
                    description="",
                    rank="a",
                    learning_objectives=[],
                    estimated_time_minutes=None,
                    content_blocks=[{"imageId": "shared-file-uuid"}],
                )
            )
            delete_module_id, delete_lesson_id = uuid4(), uuid4()
            session.add(
                ModuleOrm(
                    id=delete_module_id,
                    course_version_id=delete_version_ids[2],
                    title="delete me",
                    description="",
                    rank="a",
                    learning_objectives=[],
                )
            )
            session.add(
                LessonOrm(
                    id=delete_lesson_id,
                    module_id=delete_module_id,
                    title="delete me",
                    description="",
                    rank="a",
                    learning_objectives=[],
                    estimated_time_minutes=None,
                    content_blocks=[{"imageId": "shared-file-uuid"}],
                )
            )
            assignment_id, assignment_version_id = uuid4(), uuid4()
            session.add(
                AssignmentOrm(
                    id=assignment_id,
                    course_version_id=delete_version_ids[2],
                    type=AssignmentType.PRACTICE.value,
                    source=AssignmentSource.TEACHER.value,
                    status=AssignmentStatus.DRAFT.value,
                    unit_type=UnitType.LESSON.value,
                    unit_id=delete_lesson_id,
                )
            )
            session.add(
                AssignmentVersionOrm(
                    id=assignment_version_id,
                    assignment_id=assignment_id,
                    version=1,
                    title="Draft task",
                    description="",
                    content={},
                    rules={},
                )
            )
            await session.flush()
            version_repo = SqlCourseVersionRepository(session)
            await version_repo.delete_draft(delete_version_ids[2])
            await session.commit()
            assert await version_repo.read(delete_version_ids[2]) is None
            assert await version_repo.read(delete_version_ids[0]) is not None
            assert await version_repo.read(delete_version_ids[1]) is not None
            assert await version_repo.next_number(delete_course_id) == 4
            assert (
                await SqlLessonRepository(session).get_content_blocks_by_id(delete_lesson_id)
                is None
            )
            assert await SqlLessonRepository(session).get_content_blocks_by_id(
                published_lesson_id
            ) == [{"imageId": "shared-file-uuid"}]
            assert await SqlAssignmentRepository(session).read(assignment_id) is None
            assert (
                await SqlAssignmentVersionRepository(session).read_with_assignment_id(
                    assignment_id, assignment_version_id
                )
                is None
            )
            deleted_lesson = await session.get(LessonOrm, delete_lesson_id)
            assert deleted_lesson.content_blocks == [{"imageId": "shared-file-uuid"}]
            remaining_versions = list(
                await session.scalars(
                    select(CourseVersionOrm).where(
                        CourseVersionOrm.course_id == delete_course_id,
                        CourseVersionOrm.deleted_at.is_(None),
                    )
                )
            )
            assert {version.version for version in remaining_versions} == {1, 2}

            blocked_course_id, blocked_v1_id, blocked_v2_id, blocked_module_id = (
                uuid4(),
                uuid4(),
                uuid4(),
                uuid4(),
            )
            session.add(
                CourseOrm(
                    id=blocked_course_id,
                    creator_id=uuid4(),
                    organization_id=uuid4(),
                    visibility="private",
                    enrollment_mode="open",
                )
            )
            await session.flush()
            for version_number, blocked_version_id, version_status in (
                (1, blocked_v1_id, "archived"),
                (2, blocked_v2_id, "draft"),
            ):
                session.add(
                    CourseVersionOrm(
                        id=blocked_version_id,
                        course_id=blocked_course_id,
                        version=version_number,
                        title=f"v{version_number}",
                        description="",
                        difficulty="beginner",
                        tags=[],
                        image_url=None,
                        learning_objectives=[],
                        course_settings={},
                        assignment_settings={},
                        status=version_status,
                        changelog=None,
                        published_at=None,
                    )
                )
            await session.flush()
            session.add(
                ModuleOrm(
                    id=blocked_module_id,
                    course_version_id=blocked_v2_id,
                    title="with results",
                    description="",
                    rank="a",
                    learning_objectives=[],
                )
            )
            blocked_progress_id = uuid4()
            session.add(
                CourseProgressOrm(
                    id=blocked_progress_id,
                    member_id=uuid4(),
                    course_id=blocked_course_id,
                    progress_percent=0,
                )
            )
            await session.flush()
            blocked_module_progress_id = uuid4()
            session.add(
                ModuleProgressOrm(
                    id=blocked_module_progress_id,
                    course_progress_id=blocked_progress_id,
                    module_id=blocked_module_id,
                )
            )
            member_id, member_user_id = uuid4(), uuid4()
            session.add(
                MemberOrm(
                    id=member_id,
                    course_id=blocked_course_id,
                    course_version_id=blocked_v2_id,
                    role="student",
                    user_id=member_user_id,
                )
            )
            await session.commit()
            with pytest.raises(ValueError, match="learning results"):
                await SqlCourseVersionRepository(session).delete_draft(blocked_v2_id)
            await session.rollback()
            assert await SqlCourseVersionRepository(session).read(blocked_v2_id) is not None
            assert await session.get(MemberOrm, member_id) is not None
            assert await session.get(ModuleProgressOrm, blocked_module_progress_id) is not None

            await session.execute(
                update(LessonOrm).where(LessonOrm.id == lesson_ids[3]).values(deleted_at=now)
            )
            await session.flush()
            assert await lesson_repo.read_active_for_update(lesson_ids[3]) is None
            assert await lesson_repo.get_content_blocks_by_id(lesson_ids[3]) is None
            assert await lesson_repo.get_by_id_basic_info(lesson_ids[3]) is None
    finally:
        task = asyncio.create_task(cleanup())
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            await task
            raise


@pytest.mark.asyncio
async def test_material_delete_dependency_queries_on_isolated_postgresql() -> None:
    assert DATABASE_URL is not None
    await _check_material_dependencies(DATABASE_URL)
