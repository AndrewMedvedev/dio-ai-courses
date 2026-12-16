import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from src.courses.application.catalog.dtos.module import CopyModuleDTO
from src.courses.application.catalog.dtos.position import RelativePosition
from src.courses.domain.assessment.enums import AssignmentStatus, UnitType
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.infra.assessment.database.models import AssignmentOrm, AssignmentVersionOrm
from src.courses.infra.catalog.database.models import LessonOrm, ModuleOrm
from src.courses.infra.catalog.database.repos.module import SqlModuleRepository


def _rows(values):
    return SimpleNamespace(all=lambda: values)


def _setup(source_status, *, include_lessons=True, include_assignments=True, position_rows=()):
    target_version, source_module_id = uuid4(), uuid4()
    source_version = (
        target_version if source_status == CourseVersionStatus.DRAFT.value else uuid4()
    )
    source_module = ModuleOrm(
        id=source_module_id,
        course_version_id=source_version,
        title="source module",
        description="desc",
        rank="a",
        learning_objectives=[{"deep": [1]}],
    )
    source_lessons = [
        LessonOrm(
            id=uuid4(),
            module_id=source_module_id,
            title=f"lesson-{rank}",
            description="desc",
            rank=rank,
            learning_objectives=[{"goal": [rank]}],
            estimated_time_minutes=rank,
            content_blocks=[{"block": {"nested": [rank]}}],
        )
        for rank in (1, 2)
    ]
    source_assignments = []
    revisions = []
    if include_assignments:
        statuses = (
            (AssignmentStatus.DRAFT.value, AssignmentStatus.PUBLISHED.value)
            if source_status == CourseVersionStatus.DRAFT.value
            else (AssignmentStatus.PUBLISHED.value,)
        )
        for unit_type, unit_id in [
            (UnitType.MODULE.value, source_module_id),
            *((UnitType.LESSON.value, lesson.id) for lesson in source_lessons),
        ]:
            for status in statuses:
                assignment = AssignmentOrm(
                    id=uuid4(),
                    course_version_id=source_version,
                    type="practice",
                    source="teacher",
                    status=status,
                    unit_type=unit_type,
                    unit_id=unit_id,
                )
                source_assignments.append(assignment)
                revisions.append(
                    AssignmentVersionOrm(
                        id=uuid4(),
                        assignment_id=assignment.id,
                        version=2,
                        title="revision",
                        description="desc",
                        content={"nested": [2]},
                        rules={"nested": {"rule": True}},
                    )
                )
        source_assignments.append(
            AssignmentOrm(
                id=uuid4(),
                course_version_id=source_version,
                type="test",
                source="teacher",
                status=AssignmentStatus.PUBLISHED.value,
                unit_type=UnitType.COURSE.value,
                unit_id=uuid4(),
            )
        )

    execute_results = [
        SimpleNamespace(
            one_or_none=Mock(return_value=(source_module, source_version, source_status))
        ),
        SimpleNamespace(all=Mock(return_value=list(position_rows))),
    ]
    scalar_values = [CourseVersionStatus.DRAFT.value, source_module_id]
    scalar_rows = []
    if include_lessons:
        scalar_rows.append(_rows(source_lessons))
    if include_assignments:
        scalar_rows.extend([_rows(source_assignments), _rows(revisions)])
    session = SimpleNamespace(
        execute=AsyncMock(side_effect=execute_results),
        scalar=AsyncMock(side_effect=scalar_values),
        scalars=AsyncMock(side_effect=scalar_rows),
        add_all=Mock(),
        flush=AsyncMock(),
    )
    repo = object.__new__(SqlModuleRepository)
    repo._session = session  # type: ignore[assignment]
    return (
        repo,
        session,
        source_module,
        source_lessons,
        source_assignments,
        revisions,
        source_version,
        target_version,
        source_module_id,
    )


@pytest.mark.parametrize(
    ("source_status", "expected_statuses"),
    [
        (CourseVersionStatus.PUBLISHED.value, {AssignmentStatus.PUBLISHED.value}),
        (CourseVersionStatus.ARCHIVED.value, {AssignmentStatus.PUBLISHED.value}),
        (
            CourseVersionStatus.DRAFT.value,
            {AssignmentStatus.DRAFT.value, AssignmentStatus.PUBLISHED.value},
        ),
    ],
)
@pytest.mark.parametrize("copy_lessons", [True, False])
@pytest.mark.parametrize("copy_content", [True, False])
def test_copy_module_copies_only_selected_units_with_new_ids_and_order(
    source_status, expected_statuses, copy_lessons, copy_content
):
    async def run():
        (
            repo,
            session,
            source_module,
            source_lessons,
            source_assignments,
            revisions,
            _,
            target_version,
            source_module_id,
        ) = _setup(
            source_status,
            include_lessons=copy_lessons,
            include_assignments=True,
        )
        copied = await repo.copy_to_draft(
            source_module_id,
            target_version,
            dto=CopyModuleDTO(
                source_module_id=source_module_id,
                copy_lessons=copy_lessons,
                copy_content=copy_content,
                copy_assignments=True,
            ),
            copy_content=copy_content,
            copy_assignments=True,
        )
        pending = session.add_all.call_args.args[0]
        new_module = next(item for item in pending if isinstance(item, ModuleOrm))
        new_lessons = [item for item in pending if isinstance(item, LessonOrm)]
        new_assignments = [item for item in pending if isinstance(item, AssignmentOrm)]
        new_revisions = [item for item in pending if isinstance(item, AssignmentVersionOrm)]
        assert new_module.id != source_module.id
        assert copied.id == new_module.id
        assert copied.course_version_id == target_version
        assert (
            [item.rank for item in new_lessons] == [lesson.rank for lesson in source_lessons]
            if copy_lessons
            else not new_lessons
        )
        assert len(new_lessons) == (len(source_lessons) if copy_lessons else 0)
        assert all(item.id not in {lesson.id for lesson in source_lessons} for item in new_lessons)
        assert all(item.module_id == new_module.id for item in new_lessons)
        if copy_content and copy_lessons:
            new_lessons[0].content_blocks[0]["block"]["nested"].append(99)
            assert source_lessons[0].content_blocks[0]["block"]["nested"] == [1]
        elif copy_lessons:
            assert all(item.content_blocks == [] for item in new_lessons)
        expected_assignment_count = (1 + len(source_lessons) * int(copy_lessons)) * len(
            expected_statuses
        )
        assert len(new_assignments) == expected_assignment_count
        assert len(new_revisions) == expected_assignment_count
        assert {item.status for item in new_assignments} == expected_statuses
        assert all(item.version == 1 for item in new_revisions)
        assert all(item.course_version_id == target_version for item in new_assignments)
        assert all(item.unit_type != UnitType.COURSE.value for item in new_assignments)
        lesson_copy_ids = {item.id for item in new_lessons}
        assert all(
            item.unit_id == new_module.id
            if item.unit_type == UnitType.MODULE.value
            else item.unit_id in lesson_copy_ids
            for item in new_assignments
        )
        new_revisions[0].content["nested"].append(77)
        source_revision = next(
            rev for rev in revisions if rev.assignment_id == source_assignments[0].id
        )
        assert source_revision.content == {"nested": [2]}
        assert session.scalars.await_count == (3 if copy_lessons else 2)
        if source_status == CourseVersionStatus.DRAFT.value:
            assignment_query = session.scalars.await_args_list[-2].args[0]
            compiled = assignment_query.compile(dialect=postgresql.dialect())
            assert any(
                set(value) == expected_statuses
                for value in compiled.params.values()
                if isinstance(value, (list, tuple))
            )

    asyncio.run(run())


def test_copy_module_position_and_repeat_create_independent_module_ids():
    async def run():
        anchor = SimpleNamespace(id=uuid4(), rank="b")
        repo, session, _, _, _, _, _, target_version, source_module_id = _setup(
            CourseVersionStatus.PUBLISHED.value,
            include_lessons=False,
            include_assignments=False,
            position_rows=[anchor],
        )
        dto = CopyModuleDTO(
            source_module_id=source_module_id,
            copy_lessons=False,
            position=RelativePosition(before_id=anchor.id),
        )
        first = await repo.copy_to_draft(
            source_module_id,
            target_version,
            dto=dto,
            copy_content=False,
            copy_assignments=False,
        )
        assert first.rank < anchor.rank
        second_repo, _, _, _, _, _, _, second_target, _ = _setup(
            CourseVersionStatus.PUBLISHED.value,
            include_lessons=False,
            include_assignments=False,
        )
        second = await second_repo.copy_to_draft(
            source_module_id,
            second_target,
            dto=CopyModuleDTO(source_module_id=source_module_id, copy_lessons=False),
            copy_content=False,
            copy_assignments=False,
        )
        assert first.id != second.id
        assert source_module_id not in {first.id, second.id}
        assert session.add_all.call_count == 1

    asyncio.run(run())
