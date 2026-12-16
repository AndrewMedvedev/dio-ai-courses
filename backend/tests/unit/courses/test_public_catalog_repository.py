from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from ddf.application.dtos import OffsetPagination
from sqlalchemy.dialects import postgresql

from src.courses.application.catalog.dtos.course import PublicCourseFilters
from src.courses.application.catalog.dtos.settings import AssignmentSettingsDTO
from src.courses.infra.catalog.database.models import (
    CourseOrm,
    CourseVersionOrm,
    LessonOrm,
    ModuleOrm,
)
from src.courses.infra.catalog.database.repos.course import SqlCourseRepository
from src.courses.infra.catalog.database.repos.lesson import SqlLessonRepository
from src.courses.infra.catalog.database.repos.module import SqlModuleRepository


@pytest.mark.asyncio
async def test_public_module_query_is_pinned_to_selected_published_version() -> None:
    session = AsyncMock()
    result = MagicMock()
    result.all.return_value = []
    session.execute.return_value = result
    repository = SqlCourseRepository(session)
    selected_version_id = uuid4()

    await repository.select_modules_by_version_id(selected_version_id)

    statement = session.execute.await_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "course_versions.id =" in sql
    assert "course_versions.status" not in sql
    assert "courses.published_version_id" not in sql
    assert selected_version_id in statement.compile().params.values()


@pytest.mark.asyncio
async def test_public_search_order_and_exact_metadata_filters_are_in_sql() -> None:
    session = AsyncMock()
    session.scalar.return_value = 0
    rows = MagicMock()
    rows.all.return_value = []
    session.scalars.return_value = rows
    repository = SqlCourseRepository(session)

    await repository.find(
        OffsetPagination(page=1, size=1),
        PublicCourseFilters(tags=["logic", "python"], difficulty="advanced", sort="title:asc"),
    )

    statement = session.scalars.await_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "course_versions.tags @>" in sql
    assert "course_versions.difficulty =" in sql
    assert "ORDER BY course_versions.title ASC, courses.id ASC" in sql


@pytest.mark.asyncio
async def test_teacher_and_student_course_queries_join_the_operation_version_and_page_once() -> (
    None
):
    session = AsyncMock()
    count_result = MagicMock()
    count_result.scalar_one_or_none.return_value = 0
    session.scalar.return_value = 0
    page_result = MagicMock()
    page_result.mappings.return_value.all.return_value = []
    session.execute.return_value = page_result
    repository = SqlCourseRepository(session)
    pagination = OffsetPagination(page=1, size=5)

    await repository.find_user_courses(uuid4(), pagination, organization_id=uuid4())
    teacher_stmt = session.execute.await_args.args[0]
    teacher_sql = str(teacher_stmt.compile(dialect=postgresql.dialect()))
    assert "working_version.status IN" in teacher_sql
    assert "published_version.id = courses.published_version_id" in teacher_sql
    assert (
        "CASE WHEN (working_version.id IS NOT NULL) THEN working_version.image_url" in teacher_sql
    )
    assert (
        "coalesce(CASE WHEN (working_version.id IS NOT NULL) THEN working_version.tags"
        in teacher_sql
    )
    assert "::JSONB" in teacher_sql
    select_clause = teacher_sql.split("FROM courses", maxsplit=1)[0]
    assert select_clause.count("courses.published_version_id") == 1
    assert "courses.deleted_at IS NULL" in teacher_sql
    assert "LIMIT" in teacher_sql

    await repository.find_member_courses(uuid4(), pagination, organization_id=uuid4())
    student_stmt = session.execute.await_args.args[0]
    student_sql = str(student_stmt.compile(dialect=postgresql.dialect()))
    assert "members.course_version_id" in student_sql
    assert "course_versions.id" in student_sql
    assert "members.deleted_at IS NULL" in student_sql
    assert "members.role =" in student_sql
    assert "course_versions.status IN" in student_sql
    assert "student_published_version.version AS published_version" in student_sql
    assert "LIMIT" in student_sql


@pytest.mark.asyncio
async def test_learning_program_query_uses_member_binding_and_never_published_pointer() -> None:
    from types import SimpleNamespace

    session = AsyncMock()
    row = SimpleNamespace(
        course_id=uuid4(),
        course_version_id=uuid4(),
        title="Pinned",
        description="",
        difficulty="beginner",
        tags=[],
        image_url="https://example.test/pinned.png",
        learning_objectives=[],
        version=1,
        course_settings={},
        assignment_settings={},
        assignment_types=[],
    )
    result = MagicMock()
    result.one_or_none.return_value = row
    session.execute.return_value = result
    repository = SqlCourseRepository(session)

    program = await repository.get_student_learning_program(
        member_id=uuid4(),
        user_id=uuid4(),
        course_id=row.course_id,
        course_version_id=row.course_version_id,
    )

    sql = str(session.execute.await_args.args[0].compile(dialect=postgresql.dialect()))
    assert "course_versions.id = members.course_version_id" in sql
    assert "members.course_version_id =" in sql
    assert "members.user_id =" in sql
    assert "course_versions.status IN" in sql
    assert "course_versions.image_url" in sql
    assert "courses.published_version_id" not in sql
    assert program is not None and program.version == 1
    assert program.image_url == "https://example.test/pinned.png"


def test_module_and_lesson_assignment_type_subqueries_correlate_to_their_owning_rows() -> None:
    from sqlalchemy import select

    module_stmt = (
        select(ModuleOrm.id, SqlModuleRepository._assignment_types())
        .select_from(ModuleOrm)
        .join(CourseVersionOrm, CourseVersionOrm.id == ModuleOrm.course_version_id)
    )
    lesson_stmt = (
        select(LessonOrm.id, SqlLessonRepository._assignment_types())
        .select_from(LessonOrm)
        .join(ModuleOrm, ModuleOrm.id == LessonOrm.module_id)
        .join(CourseVersionOrm, CourseVersionOrm.id == ModuleOrm.course_version_id)
    )
    module_sql = str(module_stmt.compile(dialect=postgresql.dialect()))
    lesson_sql = str(lesson_stmt.compile(dialect=postgresql.dialect()))

    assert "assignments.unit_type =" in module_sql
    assert "assignments.unit_id = modules.id" in module_sql
    assert "assignments.course_version_id = modules.course_version_id" in module_sql
    assert "assignments.unit_type =" in lesson_sql
    assert "assignments.unit_id = lessons.id" in lesson_sql
    assert "assignments.course_version_id = modules.course_version_id" in lesson_sql
    assert "SELECT max(assignment_versions.version)" in module_sql
    assert "SELECT max(assignment_versions.version)" in lesson_sql


@pytest.mark.asyncio
async def test_learning_structure_is_loaded_in_one_ordered_batch_query() -> None:
    from types import SimpleNamespace

    version_id, module_a, module_b, lesson_a1, lesson_a2 = (uuid4() for _ in range(5))
    session = AsyncMock()
    result = MagicMock()
    result.all.return_value = [
        SimpleNamespace(
            module_id=module_a,
            module_title="A",
            module_description="A description",
            module_rank="a",
            module_learning_objectives=[],
            module_assignment_types=["practice"],
            lesson_id=lesson_a1,
            lesson_title="A1",
            lesson_description="A1 description",
            lesson_rank="a",
            lesson_learning_objectives=[],
            lesson_estimated_time_minutes=5,
            lesson_assignment_types=["test"],
        ),
        SimpleNamespace(
            module_id=module_a,
            module_title="A",
            module_description="A description",
            module_rank="a",
            module_learning_objectives=[],
            module_assignment_types=["practice"],
            lesson_id=lesson_a2,
            lesson_title="A2",
            lesson_description="A2 description",
            lesson_rank="b",
            lesson_learning_objectives=[],
            lesson_estimated_time_minutes=None,
            lesson_assignment_types=[],
        ),
        SimpleNamespace(
            module_id=module_b,
            module_title="B",
            module_description="B description",
            module_rank="b",
            module_learning_objectives=[],
            module_assignment_types=[],
            lesson_id=None,
            lesson_title=None,
            lesson_description=None,
            lesson_rank=None,
            lesson_learning_objectives=None,
            lesson_estimated_time_minutes=None,
            lesson_assignment_types=None,
        ),
    ]
    session.execute.return_value = result
    repository = SqlModuleRepository(session)

    modules = await repository.select_learning_structure_by_version(version_id)

    session.execute.assert_awaited_once()
    stmt = session.execute.await_args.args[0]
    sql = str(stmt.compile(dialect=postgresql.dialect()))
    assert "modules.course_version_id =" in sql
    assert "modules.deleted_at IS NULL" in sql
    assert "lessons.deleted_at IS NULL" in sql
    assert "ORDER BY modules.rank, modules.id, lessons.rank, lessons.id" in sql
    assert "assignments.unit_id = modules.id" in sql
    assert "assignments.unit_id = lessons.id" in sql
    assert len(modules) == 2
    assert [module.id for module in modules] == [module_a, module_b]
    assert [lesson.id for lesson in modules[0].lessons] == [lesson_a1, lesson_a2]
    assert [item.value for item in modules[0].assignment_types] == ["practice"]
    assert [item.value for item in modules[0].lessons[0].assignment_types] == ["test"]
    assert modules[1].lessons == []


def test_assignment_types_correlates_to_outer_course_and_version() -> None:
    from sqlalchemy import select

    statement = (
        select(CourseOrm.id, SqlCourseRepository._assignment_types())
        .select_from(CourseOrm)
        .join(
            CourseVersionOrm,
            (CourseVersionOrm.id == CourseOrm.published_version_id)
            & (CourseVersionOrm.course_id == CourseOrm.id),
        )
    )
    serialized_settings = AssignmentSettingsDTO(
        practice_enabled=False,
        tests_enabled=True,
    ).model_dump(mode="json")
    assert serialized_settings["practice_enabled"] is False
    assert serialized_settings["tests_enabled"] is True

    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)

    assert "course_versions.id = courses.published_version_id" in sql
    assert "assignments.unit_id = courses.id" in sql
    assert "assignments.course_version_id = course_versions.id" in sql
    assert "assignment_settings" in sql
    assert "practice_enabled" in compiled.params.values()
    assert "tests_enabled" in compiled.params.values()
