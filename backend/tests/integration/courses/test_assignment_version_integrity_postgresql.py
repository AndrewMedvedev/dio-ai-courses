"""Opt-in PostgreSQL checks for Assignment ownership and independent revision numbering."""

import asyncio
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from ddf.infra.database.sqlalchemy.base import Base
from sqlalchemy import select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.courses.application.catalog.dtos.settings import AssignmentSettingsDTO
from src.courses.domain.assessment.enums import (
    AssignmentSource,
    AssignmentStatus,
    AssignmentType,
    AttemptStatus,
    UnitType,
)
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.infra.assessment.database.models import (
    AssignmentAttemptOrm,
    AssignmentEvaluationOrm,
    AssignmentOrm,
    AssignmentVersionOrm,
)
from src.courses.infra.assessment.database.repos.assignment import SqlAssignmentRepository
from src.courses.infra.assessment.database.repos.attempt import SqlAssignmentAttemptRepository
from src.courses.infra.catalog.database.models import (
    CourseOrm,
    CourseVersionOrm,
    LessonOrm,
    ModuleOrm,
)
from src.courses.infra.catalog.database.repos.course import SqlCourseRepository
from src.courses.infra.enrollment.database.models import MemberOrm

DATABASE_URL = os.environ.get("COURSE_VERSIONING_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set COURSE_VERSIONING_TEST_DATABASE_URL to an explicitly isolated PostgreSQL test database",
)


async def _check_assignment_integrity(database_url: str) -> None:
    url = make_url(database_url)
    if not url.database or not url.database.endswith("_test"):
        raise AssertionError("Refusing database URL unless the database name ends with _test")
    if not url.drivername.startswith("postgresql+"):
        raise AssertionError(
            "COURSE_VERSIONING_TEST_DATABASE_URL must use an async PostgreSQL driver"
        )

    schema = f"course_assignments_{uuid4().hex}"
    engine = create_async_engine(database_url)
    isolated_engine = engine.execution_options(schema_translate_map={None: schema})
    created = False
    tables = [
        CourseOrm.__table__,
        CourseVersionOrm.__table__,
        ModuleOrm.__table__,
        LessonOrm.__table__,
        AssignmentOrm.__table__,
        AssignmentVersionOrm.__table__,
        AssignmentAttemptOrm.__table__,
        AssignmentEvaluationOrm.__table__,
        MemberOrm.__table__,
    ]

    async def cleanup() -> None:
        try:
            if created:
                async with engine.begin() as connection:
                    await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        finally:
            await engine.dispose()

    try:
        async with engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        created = True
        async with isolated_engine.begin() as connection:
            await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))

        factory = async_sessionmaker(isolated_engine, expire_on_commit=False)
        async with factory() as session:
            now = datetime.now(UTC)
            course_id, program_v2, program_v9, other_course, other_program = (
                uuid4(),
                uuid4(),
                uuid4(),
                uuid4(),
                uuid4(),
            )
            module_v2, lesson_v2, module_v9, lesson_v9 = uuid4(), uuid4(), uuid4(), uuid4()
            course_rows = [
                CourseOrm(
                    id=course_id,
                    creator_id=uuid4(),
                    organization_id=uuid4(),
                    visibility="private",
                    enrollment_mode="open",
                ),
                CourseOrm(
                    id=other_course,
                    creator_id=uuid4(),
                    organization_id=uuid4(),
                    visibility="private",
                    enrollment_mode="open",
                ),
            ]
            session.add_all(course_rows)
            await session.flush()
            session.add_all(
                [
                    CourseVersionOrm(
                        id=program_v2,
                        course_id=course_id,
                        version=1,
                        title="v1 archived",
                        description="",
                        difficulty="beginner",
                        tags=[],
                        image_url=None,
                        learning_objectives=[],
                        course_settings={},
                        assignment_settings=AssignmentSettingsDTO(
                            practice_enabled=False,
                            tests_enabled=True,
                        ).model_dump(mode="json"),
                        status="archived",
                        changelog=None,
                        published_at=now,
                    ),
                    CourseVersionOrm(
                        id=program_v9,
                        course_id=course_id,
                        version=2,
                        title="v2 current",
                        description="",
                        difficulty="beginner",
                        tags=[],
                        image_url=None,
                        learning_objectives=[],
                        course_settings={},
                        assignment_settings=AssignmentSettingsDTO(
                            practice_enabled=True,
                            tests_enabled=False,
                        ).model_dump(mode="json"),
                        status="published",
                        changelog=None,
                        published_at=now,
                    ),
                    CourseVersionOrm(
                        id=other_program,
                        course_id=other_course,
                        version=2,
                        title="other",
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
                    ),
                ]
            )
            await session.flush()
            await session.execute(
                update(CourseOrm)
                .where(CourseOrm.id == course_id)
                .values(published_version_id=program_v9)
            )
            session.add_all(
                [
                    ModuleOrm(
                        id=module_v2,
                        course_version_id=program_v2,
                        title="m2",
                        description="",
                        rank="a",
                        learning_objectives=[],
                    ),
                    ModuleOrm(
                        id=module_v9,
                        course_version_id=program_v9,
                        title="m9",
                        description="",
                        rank="a",
                        learning_objectives=[],
                    ),
                ]
            )
            await session.flush()
            session.add_all(
                [
                    LessonOrm(
                        id=lesson_v2,
                        module_id=module_v2,
                        title="l2",
                        description="",
                        rank="a",
                        learning_objectives=[],
                        estimated_time_minutes=None,
                        content_blocks=[],
                    ),
                    LessonOrm(
                        id=lesson_v9,
                        module_id=module_v9,
                        title="l9",
                        description="",
                        rank="a",
                        learning_objectives=[],
                        estimated_time_minutes=None,
                        content_blocks=[],
                    ),
                ]
            )
            await session.flush()
            member_id, user_id = uuid4(), uuid4()
            session.add(
                MemberOrm(
                    id=member_id,
                    course_id=course_id,
                    course_version_id=program_v2,
                    role=MemberRole.STUDENT.value,
                    user_id=user_id,
                )
            )
            await session.flush()

            records = [
                (program_v2, UnitType.COURSE, course_id, 7),
                (program_v9, UnitType.COURSE, course_id, 1),
                (program_v2, UnitType.MODULE, module_v2, 4),
                (program_v9, UnitType.MODULE, module_v9, 1),
                (program_v2, UnitType.LESSON, lesson_v2, 6),
                (program_v9, UnitType.LESSON, lesson_v9, 1),
            ]
            assignments = []
            for version_id, unit_type, unit_id, assignment_revision in records:
                assignment_id, revision_id = uuid4(), uuid4()
                assignments.append(
                    (
                        assignment_id,
                        revision_id,
                        version_id,
                        unit_type,
                        unit_id,
                        assignment_revision,
                    )
                )
                session.add(
                    AssignmentOrm(
                        id=assignment_id,
                        course_version_id=version_id,
                        type=AssignmentType.PRACTICE.value,
                        source=AssignmentSource.TEACHER.value,
                        status=AssignmentStatus.PUBLISHED.value,
                        unit_type=unit_type.value,
                        unit_id=unit_id,
                    )
                )
                session.add(
                    AssignmentVersionOrm(
                        id=revision_id,
                        assignment_id=assignment_id,
                        version=assignment_revision,
                        title="Independent numbering",
                        description="",
                        content={},
                        rules={},
                    )
                )
            await session.flush()
            for version_id in (program_v2, program_v9):
                test_assignment_id, test_revision_id = uuid4(), uuid4()
                session.add(
                    AssignmentOrm(
                        id=test_assignment_id,
                        course_version_id=version_id,
                        type=AssignmentType.TEST.value,
                        source=AssignmentSource.TEACHER.value,
                        status=AssignmentStatus.PUBLISHED.value,
                        unit_type=UnitType.COURSE.value,
                        unit_id=course_id,
                    )
                )
                session.add(
                    AssignmentVersionOrm(
                        id=test_revision_id,
                        assignment_id=test_assignment_id,
                        version=1,
                        title="Course-level test",
                        description="",
                        content={},
                        rules={},
                    )
                )
            await session.flush()

            historical_assignment_id, historical_revision_id = assignments[0][0], assignments[0][1]
            attempt_id, evaluation_id = uuid4(), uuid4()
            session.add(
                AssignmentAttemptOrm(
                    id=attempt_id,
                    assignment_id=historical_assignment_id,
                    version_id=historical_revision_id,
                    member_id=member_id,
                    attempt=1,
                    status=AttemptStatus.IN_PROGRESS.value,
                    answers={"answer": "saved"},
                    expires_at=None,
                )
            )
            await session.flush()
            session.add(
                AssignmentEvaluationOrm(
                    id=evaluation_id,
                    attempt_id=attempt_id,
                    examiner_type="teacher",
                    examiner_id=uuid4(),
                    status="completed",
                    result="passed",
                    score=10.0,
                    feedback="Saved grade",
                    completed_at=now,
                )
            )
            second_revision_id = uuid4()
            session.add(
                AssignmentVersionOrm(
                    id=second_revision_id,
                    assignment_id=historical_assignment_id,
                    version=8,
                    title="New revision",
                    description="",
                    content={},
                    rules={},
                )
            )
            await session.flush()
            latest_revision_id = await session.scalar(
                select(AssignmentVersionOrm.id)
                .where(AssignmentVersionOrm.assignment_id == historical_assignment_id)
                .order_by(AssignmentVersionOrm.version.desc())
                .limit(1)
            )
            assert latest_revision_id == second_revision_id
            historical_attempt = (
                await session.execute(
                    select(AssignmentAttemptOrm).where(AssignmentAttemptOrm.id == attempt_id)
                )
            ).scalar_one()
            historical_evaluation = (
                await session.execute(
                    select(AssignmentEvaluationOrm).where(
                        AssignmentEvaluationOrm.id == evaluation_id
                    )
                )
            ).scalar_one()
            assert historical_attempt.version_id == historical_revision_id
            assert historical_attempt.answers == {"answer": "saved"}
            assert historical_evaluation.score == 10.0

            assignment_types = SqlCourseRepository._assignment_types()
            for version_id, expected_types in (
                (program_v2, [AssignmentType.TEST.value]),
                (program_v9, [AssignmentType.PRACTICE.value]),
            ):
                visible_types = await session.scalar(
                    select(assignment_types)
                    .select_from(CourseOrm)
                    .join(
                        CourseVersionOrm,
                        CourseVersionOrm.course_id == CourseOrm.id,
                    )
                    .where(CourseVersionOrm.id == version_id)
                )
                assert visible_types == expected_types

            assignment_repo = SqlAssignmentRepository(session)
            attempt_repo = SqlAssignmentAttemptRepository(session)

            edge_ids = {
                "no_revision": uuid4(),
                "deleted_only": uuid4(),
                "multiple_active": uuid4(),
                "deleted_latest": uuid4(),
            }
            session.add_all(
                [
                    AssignmentOrm(
                        id=assignment_id,
                        course_version_id=other_program,
                        type=AssignmentType.PRACTICE.value,
                        source=AssignmentSource.TEACHER.value,
                        status=AssignmentStatus.PUBLISHED.value,
                        unit_type=UnitType.COURSE.value,
                        unit_id=other_course,
                    )
                    for assignment_id in edge_ids.values()
                ]
            )
            await session.flush()
            edge_revisions = [
                ("deleted_only", 1, now),
                ("multiple_active", 1, None),
                ("multiple_active", 2, None),
                ("deleted_latest", 1, None),
                ("deleted_latest", 2, now),
            ]
            session.add_all(
                [
                    AssignmentVersionOrm(
                        id=uuid4(),
                        assignment_id=edge_ids[name],
                        version=revision,
                        title=f"{name} revision {revision}",
                        description="",
                        content={},
                        rules={},
                        created_at=now,
                        updated_at=now,
                        deleted_at=deleted_at,
                    )
                    for name, revision, deleted_at in edge_revisions
                ]
            )
            await session.flush()
            edge_result = await assignment_repo.list_ids_for_unit(
                other_course,
                other_course,
                other_program,
                UnitType.COURSE,
                AssignmentType.PRACTICE,
            )
            assert set(edge_result) == {
                edge_ids["multiple_active"],
                edge_ids["deleted_latest"],
            }
            assert len(edge_result) == len(set(edge_result)) == 2
            for version_id, unit_type, unit_id, _revision in records:
                available = await assignment_repo.list_ids_for_unit(
                    unit_id, course_id, version_id, unit_type, AssignmentType.PRACTICE
                )
                assert len(available) == 1
                for other_unit_type in UnitType:
                    if other_unit_type is not unit_type:
                        assert (
                            await assignment_repo.list_ids_for_unit(
                                unit_id,
                                course_id,
                                version_id,
                                other_unit_type,
                                AssignmentType.PRACTICE,
                            )
                            == []
                        )

                resumed = await attempt_repo.read_in_progress_attempt(
                    member_id,
                    unit_id,
                    unit_type=unit_type,
                    assignment_type=AssignmentType.PRACTICE,
                    course_version_id=version_id,
                )
                if version_id == program_v2 and unit_type is UnitType.COURSE:
                    assert resumed is not None
                    assert resumed.id == attempt_id
                    assert resumed.version_id == historical_revision_id
                else:
                    assert resumed is None

                if version_id == program_v2:
                    assert (
                        await attempt_repo.read_in_progress_attempt(
                            member_id,
                            unit_id,
                            unit_type=unit_type,
                            assignment_type=AssignmentType.PRACTICE,
                            course_version_id=program_v9,
                        )
                        is None
                    )

                if version_id == program_v9:
                    assert resumed is None
                    attempt_from_pinned_version = await attempt_repo.read_in_progress_attempt(
                        member_id,
                        unit_id,
                        unit_type=unit_type,
                        assignment_type=AssignmentType.PRACTICE,
                        course_version_id=program_v2,
                    )
                    if unit_type is UnitType.COURSE:
                        assert attempt_from_pinned_version is not None
                        assert attempt_from_pinned_version.id == attempt_id
                        assert attempt_from_pinned_version.version_id == historical_revision_id
                    else:
                        assert attempt_from_pinned_version is None

            for (
                assignment_id,
                revision_id,
                version_id,
                unit_type,
                unit_id,
                assignment_revision,
            ) in assignments:
                stored = (
                    await session.execute(
                        select(AssignmentOrm).where(AssignmentOrm.id == assignment_id)
                    )
                ).scalar_one()
                assert stored.course_version_id == version_id
                assert stored.unit_type == unit_type.value and stored.unit_id == unit_id
                stored_revision = (
                    await session.execute(
                        select(AssignmentVersionOrm).where(AssignmentVersionOrm.id == revision_id)
                    )
                ).scalar_one()
                program_number = await session.scalar(
                    select(CourseVersionOrm.version).where(CourseVersionOrm.id == version_id)
                )
                assert stored_revision.version == assignment_revision
                assert stored_revision.version != program_number
            course_assignments = [row for row in assignments if row[3] is UnitType.COURSE]
            assert course_assignments[0][4] == course_assignments[1][4] == course_id
            assert course_assignments[0][0] != course_assignments[1][0]

            deleted_id = assignments[0][0]
            await session.execute(
                update(AssignmentOrm).where(AssignmentOrm.id == deleted_id).values(deleted_at=now)
            )
            assert await SqlAssignmentRepository(session).read(deleted_id) is None
            assert await SqlAssignmentRepository(session).read(assignments[1][0]) is not None
    finally:
        task = asyncio.create_task(cleanup())
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            await task
            raise


@pytest.mark.asyncio
async def test_assignment_ownership_and_revision_independence_on_isolated_postgresql() -> None:
    assert DATABASE_URL is not None
    await _check_assignment_integrity(DATABASE_URL)
