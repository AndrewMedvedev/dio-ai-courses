"""Opt-in PostgreSQL regression for teacher queues across published course versions."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from ddf.application.dtos import OffsetPagination
from ddf.infra.database.sqlalchemy.base import Base
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.courses.domain.assessment.enums import (
    AssignmentSource,
    AssignmentStatus,
    AssignmentType,
    AttemptStatus,
    EvaluationResult,
    EvaluationStatus,
    ExaminerType,
    UnitType,
)
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.infra.assessment.database.models import (
    AssignmentAttemptOrm,
    AssignmentEvaluationOrm,
    AssignmentOrm,
    AssignmentVersionOrm,
)
from src.courses.infra.assessment.database.repos.attempt import SqlAssignmentAttemptRepository
from src.courses.infra.catalog.database.models import (
    CourseOrm,
    CourseVersionOrm,
    LessonOrm,
    ModuleOrm,
)
from src.courses.infra.enrollment.database.models import MemberOrm

DATABASE_URL = os.environ.get("COURSE_VERSIONING_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set COURSE_VERSIONING_TEST_DATABASE_URL to an explicitly isolated PostgreSQL *_test database",
)


@pytest.mark.asyncio
async def test_teacher_queue_filters_all_published_versions_and_review_policy() -> None:
    url = make_url(DATABASE_URL)
    if not url.database or not url.database.endswith("_test"):
        raise AssertionError("Refusing database URL unless the database name ends with _test")
    if not url.drivername.startswith("postgresql+"):
        raise AssertionError("COURSE_VERSIONING_TEST_DATABASE_URL must use async PostgreSQL")

    schema = f"teacher_queue_{uuid4().hex}"
    engine = create_async_engine(DATABASE_URL)
    isolated = engine.execution_options(schema_translate_map={None: schema})
    tables = [
        CourseOrm.__table__,
        CourseVersionOrm.__table__,
        ModuleOrm.__table__,
        LessonOrm.__table__,
        MemberOrm.__table__,
        AssignmentOrm.__table__,
        AssignmentVersionOrm.__table__,
        AssignmentAttemptOrm.__table__,
        AssignmentEvaluationOrm.__table__,
    ]
    created = False
    try:
        async with engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        created = True
        async with isolated.begin() as connection:
            await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))

        now = datetime.now(UTC)
        course_id, other_course_id, org_id = uuid4(), uuid4(), uuid4()
        version_ids = [uuid4() for _ in range(4)]
        other_version_id = uuid4()
        policies = ("teacher_only", "ai_only", "hybrid", "teacher_only")
        specs = [
            # course version, policy, attempt status, AI completed, teacher completed, deleted member
            (0, "teacher_only", AttemptStatus.SUBMITTED, False, False, False),
            (0, "teacher_only", AttemptStatus.SUBMITTED, False, True, False),
            (0, "teacher_only", AttemptStatus.SUBMITTED, False, False, False),
            (1, "ai_only", AttemptStatus.SUBMITTED, False, False, False),
            (2, "hybrid", AttemptStatus.SUBMITTED, False, False, False),
            (2, "hybrid", AttemptStatus.SUBMITTED, True, False, False),
            (2, "hybrid", AttemptStatus.SUBMITTED, True, False, False),
            (2, "hybrid", AttemptStatus.SUBMITTED, True, True, False),
            (3, "teacher_only", AttemptStatus.IN_PROGRESS, False, False, False),
            (0, "teacher_only", AttemptStatus.SUBMITTED, False, False, True),
        ]
        factory = async_sessionmaker(isolated, expire_on_commit=False)
        async with factory() as session:
            session.add_all(
                [
                    CourseOrm(
                        id=course_id,
                        creator_id=uuid4(),
                        organization_id=org_id,
                        visibility="private",
                        enrollment_mode="open",
                    ),
                    CourseOrm(
                        id=other_course_id,
                        creator_id=uuid4(),
                        organization_id=org_id,
                        visibility="private",
                        enrollment_mode="open",
                    ),
                ]
            )
            await session.flush()
            session.add_all(
                [
                    CourseVersionOrm(
                        id=version_ids[i],
                        course_id=course_id,
                        version=i + 1,
                        title=f"v{i + 1}",
                        description="",
                        difficulty="beginner",
                        tags=[],
                        learning_objectives=[],
                        course_settings={},
                        assignment_settings={"evaluation_policy": policies[i]},
                        status=(
                            CourseVersionStatus.PUBLISHED
                            if i == 3
                            else CourseVersionStatus.ARCHIVED
                        ).value,
                        changelog=None,
                        published_at=now,
                    )
                    for i in range(4)
                ]
            )
            session.add(
                CourseVersionOrm(
                    id=other_version_id,
                    course_id=other_course_id,
                    version=1,
                    title="other course v1",
                    description="",
                    difficulty="beginner",
                    tags=[],
                    learning_objectives=[],
                    course_settings={},
                    assignment_settings={"evaluation_policy": "teacher_only"},
                    status=CourseVersionStatus.PUBLISHED.value,
                    changelog=None,
                    published_at=now,
                )
            )
            await session.flush()

            for version_index, policy, status, ai_done, teacher_done, member_deleted in specs:
                member_id, assignment_id, revision_id, attempt_id = (uuid4() for _ in range(4))
                session.add(
                    MemberOrm(
                        id=member_id,
                        course_id=course_id,
                        course_version_id=version_ids[version_index],
                        user_id=uuid4(),
                        role=MemberRole.STUDENT.value,
                        deleted_at=now if member_deleted else None,
                    )
                )
                session.add(
                    AssignmentOrm(
                        id=assignment_id,
                        course_version_id=version_ids[version_index],
                        type=AssignmentType.PRACTICE.value,
                        source=AssignmentSource.TEACHER.value,
                        status=AssignmentStatus.PUBLISHED.value,
                        unit_type=UnitType.COURSE.value,
                        unit_id=course_id,
                    )
                )
                await session.flush()
                session.add(
                    AssignmentVersionOrm(
                        id=revision_id,
                        assignment_id=assignment_id,
                        version=1,
                        title="task",
                        description="",
                        content={},
                        rules={},
                    )
                )
                session.add(
                    AssignmentAttemptOrm(
                        id=attempt_id,
                        assignment_id=assignment_id,
                        version_id=revision_id,
                        member_id=member_id,
                        attempt=1,
                        status=status.value,
                        answers={},
                    )
                )
                if ai_done or teacher_done:
                    for examiner, enabled in (
                        (ExaminerType.AI, ai_done),
                        (ExaminerType.TEACHER, teacher_done),
                    ):
                        if enabled:
                            session.add(
                                AssignmentEvaluationOrm(
                                    id=uuid4(),
                                    attempt_id=attempt_id,
                                    examiner_type=examiner.value,
                                    examiner_id=uuid4(),
                                    status=EvaluationStatus.COMPLETED.value,
                                    result=EvaluationResult.PASSED.value,
                                    score=1,
                                    feedback="ok",
                                    completed_at=now,
                                )
                            )

            foreign_member_id, foreign_assignment_id, foreign_revision_id, foreign_attempt_id = (
                uuid4() for _ in range(4)
            )
            session.add_all(
                [
                    MemberOrm(
                        id=foreign_member_id,
                        course_id=other_course_id,
                        course_version_id=other_version_id,
                        user_id=uuid4(),
                        role=MemberRole.STUDENT.value,
                    ),
                    AssignmentOrm(
                        id=foreign_assignment_id,
                        course_version_id=other_version_id,
                        type=AssignmentType.PRACTICE.value,
                        source=AssignmentSource.TEACHER.value,
                        status=AssignmentStatus.PUBLISHED.value,
                        unit_type=UnitType.COURSE.value,
                        unit_id=other_course_id,
                    ),
                ]
            )
            await session.flush()
            session.add_all(
                [
                    AssignmentVersionOrm(
                        id=foreign_revision_id,
                        assignment_id=foreign_assignment_id,
                        version=1,
                        title="other course task",
                        description="",
                        content={},
                        rules={},
                    ),
                    AssignmentAttemptOrm(
                        id=foreign_attempt_id,
                        assignment_id=foreign_assignment_id,
                        version_id=foreign_revision_id,
                        member_id=foreign_member_id,
                        attempt=1,
                        status=AttemptStatus.SUBMITTED.value,
                        answers={},
                    ),
                ]
            )

            await session.commit()
            repo = SqlAssignmentAttemptRepository(session)
            first_page = await repo.read_course_attempts(
                course_id, OffsetPagination(page=1, size=2), needs_review=True
            )
            second_page = await repo.read_course_attempts(
                course_id, OffsetPagination(page=2, size=2), needs_review=True
            )
            assert first_page.meta.total == second_page.meta.total == 4
            assert len(first_page.items) == len(second_page.items) == 2
            first_ids = {item.id for item in first_page.items}
            second_ids = {item.id for item in second_page.items}
            assert first_ids.isdisjoint(second_ids)
            assert len(first_ids | second_ids) == 4
            assert {item.course_version_id for item in first_page.items + second_page.items} == {
                version_ids[0],
                version_ids[2],
            }
            assert {item.course_version for item in first_page.items + second_page.items} == {1, 3}
            assert foreign_attempt_id not in first_ids | second_ids

            all_rows = await repo.read_course_attempts(
                course_id, OffsetPagination(page=1, size=20)
            )
            assert all_rows.meta.total == 9
            assert len({item.id for item in all_rows.items}) == 9
            assert foreign_attempt_id not in {item.id for item in all_rows.items}
            assert {item.course_version for item in all_rows.items} == {1, 2, 3, 4}
            false_rows = await repo.read_course_attempts(
                course_id, OffsetPagination(page=1, size=20), needs_review=False
            )
            assert false_rows.meta.total == 5
            assert foreign_attempt_id not in {item.id for item in false_rows.items}
            false_ids = {item.id for item in false_rows.items}
            assert false_ids.isdisjoint(first_ids | second_ids)
    finally:
        try:
            if created:
                async with engine.begin() as connection:
                    await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        finally:
            await engine.dispose()
