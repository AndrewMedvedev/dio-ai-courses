import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from src.courses.domain.assessment.enums import AssignmentStatus, UnitType
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.infra.assessment.database.models import AssignmentOrm, AssignmentVersionOrm
from src.courses.infra.catalog.database.models import CourseVersionOrm, LessonOrm, ModuleOrm
from src.courses.infra.catalog.database.repos.version import SqlCourseVersionRepository


@pytest.mark.parametrize(
    "source_status",
    [CourseVersionStatus.PUBLISHED.value, CourseVersionStatus.ARCHIVED.value],
)
def test_program_clone_selects_only_published_assignments(source_status: str) -> None:
    async def run() -> None:
        session = SimpleNamespace(
            scalar=AsyncMock(side_effect=[source_status, uuid4()]),
            scalars=AsyncMock(return_value=SimpleNamespace(all=list)),
            add_all=Mock(),
        )
        repository = object.__new__(SqlCourseVersionRepository)
        repository._session = session

        await repository.clone_structure(
            uuid4(),
            uuid4(),
            copy_modules=False,
            copy_lessons=False,
            copy_content=False,
            copy_assignments=True,
        )

        statement = session.scalars.await_args.args[0]
        compiled = statement.compile(dialect=postgresql.dialect())
        assert "assignments.status IN" in str(compiled)
        assert [AssignmentStatus.PUBLISHED.value] in compiled.params.values()
        assert "assignments.deleted_at IS NULL" in str(compiled)

    asyncio.run(run())


@pytest.mark.parametrize(
    ("copy_modules", "copy_lessons", "copy_content", "copy_assignments"),
    [
        (True, True, True, True),
        (True, True, False, True),
        (True, False, True, True),
        (False, False, False, True),
        (True, True, True, False),
    ],
)
def test_clone_builds_independent_target_graph_and_batches_reads(
    copy_modules, copy_lessons, copy_content, copy_assignments
):
    async def run():

        source_version, target_version, course_id = uuid4(), uuid4(), uuid4()
        module = ModuleOrm(
            id=uuid4(),
            course_version_id=source_version,
            title="M",
            description="D",
            rank="a",
            learning_objectives=[{"x": [1]}],
        )
        lesson = LessonOrm(
            id=uuid4(),
            module_id=module.id,
            title="L",
            description="D",
            rank="a",
            learning_objectives=[{"y": [2]}],
            estimated_time_minutes=10,
            content_blocks=[{"ref": str(module.id), "nested": [3]}],
        )
        assignments = [
            AssignmentOrm(
                id=uuid4(),
                course_version_id=source_version,
                type="test",
                source="teacher",
                status="published",
                unit_type=UnitType.COURSE.value,
                unit_id=course_id,
            ),
            AssignmentOrm(
                id=uuid4(),
                course_version_id=source_version,
                type="test",
                source="teacher",
                status="published",
                unit_type=UnitType.MODULE.value,
                unit_id=module.id,
            ),
            AssignmentOrm(
                id=uuid4(),
                course_version_id=source_version,
                type="test",
                source="teacher",
                status="published",
                unit_type=UnitType.LESSON.value,
                unit_id=lesson.id,
            ),
        ]
        revisions = [
            AssignmentVersionOrm(
                id=uuid4(),
                assignment_id=a.id,
                version=n,
                title=f"V{n}",
                description="D",
                content={"nested": [n]},
                rules={"rule": {"n": n}},
            )
            for a in assignments
            for n in (1, 2)
        ]
        results = []
        if copy_modules:
            results.append([module])
            if copy_lessons:
                results.append([lesson])
        if copy_assignments:
            results.extend([assignments, revisions])

        async def scalars(statement):
            return SimpleNamespace(all=lambda: results.pop(0))

        session = SimpleNamespace(
            scalar=AsyncMock(side_effect=[CourseVersionStatus.PUBLISHED.value, course_id]),
            scalars=AsyncMock(side_effect=scalars),
            add_all=Mock(),
        )
        repo = object.__new__(SqlCourseVersionRepository)
        repo._session = session
        await repo.clone_structure(
            source_version,
            target_version,
            copy_modules=copy_modules,
            copy_lessons=copy_lessons,
            copy_content=copy_content,
            copy_assignments=copy_assignments,
        )
        copied = session.add_all.call_args.args[0]
        new_modules = [item for item in copied if isinstance(item, ModuleOrm)]
        new_lessons = [item for item in copied if isinstance(item, LessonOrm)]
        new_assignments = [item for item in copied if isinstance(item, AssignmentOrm)]
        new_revisions = [item for item in copied if isinstance(item, AssignmentVersionOrm)]
        assert len(new_modules) == int(copy_modules)
        assert len(new_lessons) == int(copy_modules and copy_lessons)
        assert all(
            m.id != module.id and m.course_version_id == target_version for m in new_modules
        )
        assert all(l.id != lesson.id and l.module_id == new_modules[0].id for l in new_lessons)
        if new_lessons and copy_content:
            new_lessons[0].content_blocks[0]["nested"].append(99)
            assert lesson.content_blocks[0]["nested"] == [3]
        if copy_assignments:
            assert len(new_assignments) == 1 + int(copy_modules) + int(
                copy_modules and copy_lessons
            )
            by_type = {a.unit_type: a for a in new_assignments}
            assert by_type[UnitType.COURSE.value].unit_id == course_id
            if copy_modules:
                assert by_type[UnitType.MODULE.value].unit_id == new_modules[0].id
            if copy_modules and copy_lessons:
                assert by_type[UnitType.LESSON.value].unit_id == new_lessons[0].id
            assert all(v.version == 1 for v in new_revisions)
            assert len(new_revisions) == len(new_assignments)
            new_revisions[0].content["nested"].append(9)
            assert revisions[1].content == {"nested": [2]}
        assert session.scalars.await_count <= 4

    asyncio.run(run())


@pytest.mark.parametrize("failure", ["missing_revision", "course_mismatch"])
def test_clone_rejects_invalid_course_assignment_without_staging_partial_copy(failure):
    async def run():
        source_version, target_version, course_id = uuid4(), uuid4(), uuid4()
        assignment = AssignmentOrm(
            id=uuid4(),
            course_version_id=source_version,
            type="test",
            source="teacher",
            status=AssignmentStatus.PUBLISHED.value,
            unit_type=UnitType.COURSE.value,
            unit_id=uuid4() if failure == "course_mismatch" else course_id,
        )
        selected = [[assignment]]
        if failure == "missing_revision":
            selected.append([])

        async def scalars(statement):
            return SimpleNamespace(all=lambda: selected.pop(0))

        session = SimpleNamespace(
            scalar=AsyncMock(side_effect=[CourseVersionStatus.PUBLISHED.value, course_id]),
            scalars=AsyncMock(side_effect=scalars),
            add_all=Mock(),
        )
        repo = object.__new__(SqlCourseVersionRepository)
        repo._session = session
        expected = "no active revision" if failure == "missing_revision" else "source course"
        with pytest.raises(ValueError, match=expected):
            await repo.clone_structure(
                source_version,
                target_version,
                copy_modules=False,
                copy_lessons=False,
                copy_content=False,
                copy_assignments=True,
            )
        session.add_all.assert_not_called()
        assert session.scalars.await_count == (1 if failure == "course_mismatch" else 2)

    asyncio.run(run())


def test_next_version_number_uses_max_including_soft_deleted_rows():
    async def run() -> None:
        session = SimpleNamespace(scalar=AsyncMock(return_value=3))
        repository = object.__new__(SqlCourseVersionRepository)
        repository._session = session

        assert await repository.next_number(uuid4()) == 4
        statement = session.scalar.await_args.args[0]
        compiled = statement.compile(dialect=postgresql.dialect())
        assert "course_versions.version" in str(compiled)
        assert "course_versions.deleted_at" not in str(compiled)

    asyncio.run(run())


def test_program_clone_rejects_draft_source_before_reading_assignments() -> None:
    async def run() -> None:
        session = SimpleNamespace(
            scalar=AsyncMock(return_value=CourseVersionStatus.DRAFT.value),
            scalars=AsyncMock(),
        )
        repository = object.__new__(SqlCourseVersionRepository)
        repository._session = session

        with pytest.raises(ValueError, match="Only published or archived"):
            await repository.clone_structure(
                uuid4(),
                uuid4(),
                copy_modules=False,
                copy_lessons=False,
                copy_content=False,
                copy_assignments=True,
            )

        session.scalars.assert_not_awaited()

    asyncio.run(run())
