"""Opt-in PostgreSQL verification for publication readiness queries."""

import asyncio
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from ddf.infra.database.sqlalchemy.base import Base
from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.courses.application.assessment.dtos.version import VersionRules
from src.courses.domain.assessment.enums import AssignmentStatus, AssignmentType, UnitType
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


def test_publish_readiness_queries_on_isolated_postgresql() -> None:
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")

    async def run() -> None:
        url = make_url(DATABASE_URL)
        if not url.database or not url.database.endswith("_test"):
            raise AssertionError("Refusing database URL unless the database name ends with _test")
        if not url.drivername.startswith("postgresql+"):
            raise AssertionError("Expected an async PostgreSQL driver")

        schema = f"course_readiness_{uuid4().hex}"
        engine = create_async_engine(DATABASE_URL)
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
                course_id, version_id, module_id, lesson_id = (uuid4() for _ in range(4))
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
                        created_at=now,
                        updated_at=now,
                        course_id=course_id,
                        version=1,
                        title="Readiness",
                        description="",
                        difficulty="beginner",
                        tags=[],
                        image_url=None,
                        learning_objectives=[],
                        course_settings={"completion_policy": "all_lessons"},
                        assignment_settings={},
                        status="draft",
                        changelog=None,
                        published_at=None,
                    )
                )
                await session.flush()
                session.add_all(
                    [
                        ModuleOrm(
                            id=module_id,
                            course_version_id=version_id,
                            title="Module",
                            description="",
                            rank="a",
                            learning_objectives=[],
                        ),
                        LessonOrm(
                            id=lesson_id,
                            module_id=module_id,
                            title="Lesson without theory content",
                            description="",
                            rank="a",
                            learning_objectives=[],
                            content_blocks=[],
                        ),
                    ]
                )
                await session.flush()

                async def add_assignment(
                    unit_type, unit_id, assignment_type, *, version_active=True, rules=None
                ):
                    assignment_id = uuid4()
                    session.add(
                        AssignmentOrm(
                            id=assignment_id,
                            course_version_id=version_id,
                            type=assignment_type.value,
                            source="teacher",
                            status=AssignmentStatus.PUBLISHED.value,
                            unit_type=unit_type.value,
                            unit_id=unit_id,
                        )
                    )
                    if version_active:
                        session.add(
                            AssignmentVersionOrm(
                                id=uuid4(),
                                assignment_id=assignment_id,
                                version=1,
                                title="Active revision",
                                description="",
                                content={},
                                rules=(
                                    rules
                                    or VersionRules(
                                        required=True,
                                        max_score=10,
                                        min_score=5,
                                    ).model_dump(mode="json")
                                ),
                            )
                        )
                    return assignment_id

                await add_assignment(UnitType.COURSE, course_id, AssignmentType.PRACTICE)
                await add_assignment(UnitType.MODULE, module_id, AssignmentType.TEST)
                practice_id = await add_assignment(
                    UnitType.LESSON, lesson_id, AssignmentType.PRACTICE
                )
                test_id = await add_assignment(UnitType.LESSON, lesson_id, AssignmentType.TEST)
                await session.commit()

                repo = SqlCourseVersionRepository(session)
                ready = await repo.publish_readiness(
                    version_id, practice_enabled=True, tests_enabled=True
                )
                assert ready["modules"] == ready["lessons"] == 1
                assert ready["invalid_assignments"] == 0
                assert ready["missing_practice"] == ready["missing_tests"] == 0

                active_practice = await session.scalar(
                    select(AssignmentVersionOrm).where(
                        AssignmentVersionOrm.assignment_id == practice_id
                    )
                )
                assert active_practice is not None
                active_practice.rules = VersionRules(
                    required=True,
                    max_score=10,
                    min_score=5,
                    max_attempts=3,
                ).model_dump(mode="json")
                latest_zero = AssignmentVersionOrm(
                    assignment_id=practice_id,
                    version=2,
                    title="Latest zero-attempt revision",
                    description="",
                    content={},
                    rules=VersionRules(
                        required=True,
                        max_score=10,
                        min_score=5,
                        max_attempts=0,
                    ).model_dump(mode="json"),
                )
                session.add(latest_zero)
                await session.commit()
                zero_attempts = await repo.publish_readiness(
                    version_id, practice_enabled=True, tests_enabled=True
                )
                assert zero_attempts["missing_practice"] == 1

                latest_zero.rules = VersionRules(
                    required=True,
                    max_score=10,
                    min_score=5,
                    due_at=datetime(2000, 1, 1, tzinfo=UTC),
                ).model_dump(mode="json")
                await session.commit()
                expired = await repo.publish_readiness(
                    version_id, practice_enabled=True, tests_enabled=True
                )
                assert expired["missing_practice"] == 1

                alternate_practice_id = await add_assignment(
                    UnitType.LESSON,
                    lesson_id,
                    AssignmentType.PRACTICE,
                    rules=VersionRules(
                        required=True,
                        max_score=10,
                        min_score=5,
                        max_attempts=1,
                    ).model_dump(mode="json"),
                )
                await session.commit()
                alternate_available = await repo.publish_readiness(
                    version_id, practice_enabled=True, tests_enabled=True
                )
                assert alternate_available["missing_practice"] == 0

                alternate = await session.scalar(
                    select(AssignmentOrm).where(AssignmentOrm.id == alternate_practice_id)
                )
                assert alternate is not None
                alternate.deleted_at = now
                latest_zero.rules = VersionRules(
                    required=True,
                    max_score=10,
                    min_score=5,
                    max_attempts=1,
                    available_from=datetime(2999, 1, 1, tzinfo=UTC),
                    due_at=datetime(2999, 1, 2, tzinfo=UTC),
                ).model_dump(mode="json")
                await session.commit()
                temporarily_closed = await repo.publish_readiness(
                    version_id, practice_enabled=True, tests_enabled=True
                )
                assert temporarily_closed["missing_practice"] == 0

                latest_zero.deleted_at = now
                active_practice.deleted_at = now
                await session.commit()
                not_ready = await repo.publish_readiness(
                    version_id, practice_enabled=True, tests_enabled=True
                )
                assert not_ready["missing_practice"] == 1
                assert not_ready["missing_tests"] == 0

                bad_link = AssignmentOrm(
                    course_version_id=version_id,
                    type=AssignmentType.PRACTICE.value,
                    source="teacher",
                    status=AssignmentStatus.PUBLISHED.value,
                    unit_type=UnitType.LESSON.value,
                    unit_id=uuid4(),
                )
                session.add(bad_link)
                await session.commit()
                invalid = await repo.publish_readiness(
                    version_id, practice_enabled=False, tests_enabled=False
                )
                assert invalid["invalid_assignments"] == 1
                assert invalid["missing_practice"] == invalid["missing_tests"] == 0

        finally:
            if created:
                async with engine.begin() as connection:
                    await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            await engine.dispose()

    asyncio.run(run())
