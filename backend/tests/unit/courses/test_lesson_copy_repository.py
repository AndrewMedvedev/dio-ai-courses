import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from src.courses.application.catalog.dtos.position import RelativePosition
from src.courses.domain.assessment.enums import AssignmentStatus, UnitType
from src.courses.domain.catalog.entities import Lesson
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.infra.assessment.database.models import AssignmentOrm, AssignmentVersionOrm
from src.courses.infra.catalog.database.models import LessonOrm, ModuleOrm
from src.courses.infra.catalog.database.repos.lesson import SqlLessonRepository


def _scalars_result(values):
    return SimpleNamespace(all=lambda: values)


def _repository_session(source_status, *, assignments=(), revisions=(), rank_rows=()):
    target_version, source_module, target_module = (uuid4() for _ in range(3))
    source_version = (
        target_version if source_status == CourseVersionStatus.DRAFT.value else uuid4()
    )
    source_lesson_id = uuid4()
    source_lesson = LessonOrm(
        id=source_lesson_id,
        module_id=source_module,
        title="Source lesson",
        description="Description",
        rank="a",
        learning_objectives=[{"nested": [1]}],
        estimated_time_minutes=12,
        content_blocks=[{"nested": {"values": [2]}}],
    )
    target_module_orm = ModuleOrm(
        id=target_module,
        course_version_id=target_version,
        title="Target",
        description="",
        rank="a",
        learning_objectives=[],
    )
    selected = [
        SimpleNamespace(
            one_or_none=Mock(return_value=(source_lesson, source_version, source_status))
        ),
        SimpleNamespace(
            one_or_none=Mock(return_value=(target_module_orm, CourseVersionStatus.DRAFT.value))
        ),
        SimpleNamespace(all=Mock(return_value=rank_rows)),
    ]
    scalars = [list({source_module, target_module})]
    if assignments is not None:
        scalars.append(_scalars_result(list(assignments)))
        if assignments:
            scalars.append(_scalars_result(list(revisions)))

    session = SimpleNamespace(
        execute=AsyncMock(side_effect=selected),
        scalars=AsyncMock(side_effect=scalars),
        add_all=Mock(),
        flush=AsyncMock(),
    )
    repo = object.__new__(SqlLessonRepository)
    repo._session = session
    repo.data_mapper = SimpleNamespace(from_model=Mock())
    repo.data_mapper.from_model.side_effect = lambda orm: Lesson(
        id=orm.id,
        module_id=orm.module_id,
        title=orm.title,
        description=orm.description,
        rank=orm.rank,
        learning_objectives=orm.learning_objectives,
        content_blocks=orm.content_blocks,
        estimated_time_minutes=orm.estimated_time_minutes,
    )
    return (
        repo,
        session,
        source_lesson,
        source_lesson_id,
        source_version,
        target_version,
        target_module,
    )


def _assignment(version_id, lesson_id, status):
    assignment = AssignmentOrm(
        id=uuid4(),
        course_version_id=version_id,
        type="practice",
        source="teacher",
        status=status,
        unit_type=UnitType.LESSON.value,
        unit_id=lesson_id,
    )
    revision = AssignmentVersionOrm(
        id=uuid4(),
        assignment_id=assignment.id,
        version=3,
        title="Assignment",
        description="Description",
        content={"nested": [3]},
        rules={"nested": {"rule": True}},
    )
    return assignment, revision


@pytest.mark.parametrize(
    ("source_status", "expected_statuses"),
    [
        (CourseVersionStatus.PUBLISHED.value, [AssignmentStatus.PUBLISHED.value]),
        (CourseVersionStatus.ARCHIVED.value, [AssignmentStatus.PUBLISHED.value]),
        (
            CourseVersionStatus.DRAFT.value,
            [AssignmentStatus.DRAFT.value, AssignmentStatus.PUBLISHED.value],
        ),
    ],
)
@pytest.mark.parametrize("copy_content", [True, False])
@pytest.mark.parametrize("copy_assignments", [True, False])
def test_copy_lesson_creates_independent_graph_with_source_lifecycle(
    source_status, expected_statuses, copy_content, copy_assignments
):
    async def run():
        source_version, source_lesson_id = uuid4(), uuid4()
        all_assignments = [
            _assignment(source_version, source_lesson_id, status) for status in expected_statuses
        ]

        assignments = [pair[0] for pair in all_assignments] if copy_assignments else None
        revisions = [pair[1] for pair in all_assignments] if copy_assignments else []
        (
            repo,
            session,
            source,
            source_lesson_id,
            source_version_id,
            target_version,
            target_module,
        ) = _repository_session(source_status, assignments=assignments, revisions=revisions)
        # The source fixtures and their assignment rows share IDs/version context.
        if assignments is not None:
            for assignment in assignments:
                assignment.course_version_id = source_version_id
                assignment.unit_id = source_lesson_id
        position = RelativePosition()
        copied = await repo.copy_to_draft(
            source_lesson_id,
            target_module,
            target_version,
            position=position,
            copy_content=copy_content,
            copy_assignments=copy_assignments,
        )
        assert copied.id != source.id
        assert copied.module_id == target_module
        assert copied.learning_objectives == source.learning_objectives
        if copy_content:
            assert copied.content_blocks == source.content_blocks
            copied.content_blocks[0]["nested"]["values"].append(99)
            assert source.content_blocks[0]["nested"]["values"] == [2]
        else:
            assert copied.content_blocks == []
        pending = session.add_all.call_args.args[0]
        new_assignments = [row for row in pending if isinstance(row, AssignmentOrm)]
        new_revisions = [row for row in pending if isinstance(row, AssignmentVersionOrm)]
        expected_count = len(expected_statuses) if copy_assignments else 0
        assert len(new_assignments) == expected_count
        assert len(new_revisions) == expected_count
        if copy_assignments:
            assignment_query = session.scalars.await_args_list[1].args[0]
            compiled = assignment_query.compile(dialect=postgresql.dialect())
            selected_statuses = next(
                value
                for value in compiled.params.values()
                if isinstance(value, (list, tuple)) and set(value) <= set(expected_statuses)
            )
            assert set(selected_statuses) == set(expected_statuses)
        if new_assignments:
            assert {row.status for row in new_assignments} == set(expected_statuses)
            assert all(row.id not in {a.id for a in assignments} for row in new_assignments)
            assert all(row.unit_id == copied.id for row in new_assignments)
            assert all(row.course_version_id == target_version for row in new_assignments)
            assert all(row.version == 1 for row in new_revisions)
            assert all(
                row.id not in {revision.id for revision in revisions} for row in new_revisions
            )
            new_revisions[0].content["nested"].append(99)
            assert revisions[0].content == {"nested": [3]}
            assert new_revisions[0].rules == revisions[0].rules
        session.flush.assert_awaited_once()

    asyncio.run(run())


def test_copy_lesson_position_uses_target_container_anchor_and_repeat_gets_new_uuid():
    async def run():
        anchor_id = uuid4()
        repo, session, source, source_id, _, target_version, target_module = _repository_session(
            CourseVersionStatus.PUBLISHED.value,
            assignments=None,
            rank_rows=[SimpleNamespace(id=anchor_id, rank="b")],
        )
        first = await repo.copy_to_draft(
            source_id,
            target_module,
            target_version,
            position=RelativePosition(before_id=anchor_id),
            copy_content=True,
            copy_assignments=False,
        )
        query = session.execute.await_args_list[2].args[0]
        assert "lessons.module_id" in str(query.compile(dialect=postgresql.dialect()))
        assert first.rank < "b"
        session.execute.reset_mock()
        # A second material-copy request returns another independent entity, not an idempotent result.
        repo2, session2, _, _, _, target_version2, target_module2 = _repository_session(
            CourseVersionStatus.PUBLISHED.value,
            assignments=None,
            rank_rows=[],
        )
        second = await repo2.copy_to_draft(
            source_id,
            target_module2,
            target_version2,
            position=RelativePosition(),
            copy_content=False,
            copy_assignments=False,
        )
        assert first.id != second.id
        assert first.id != source.id
        assert second.id != source.id
        session2.add_all.assert_called_once()

    asyncio.run(run())


def test_copy_lesson_missing_revision_does_not_stage_partial_copy():
    async def run():
        source_version, source_id = uuid4(), uuid4()
        assignment, _ = _assignment(source_version, source_id, AssignmentStatus.PUBLISHED.value)
        repo, session, _, source_id, source_version_id, target_version, target_module = (
            _repository_session(
                CourseVersionStatus.PUBLISHED.value,
                assignments=[assignment],
                revisions=[],
            )
        )
        assignment.course_version_id = source_version_id
        assignment.unit_id = source_id
        with pytest.raises(ValueError, match="no active revision"):
            await repo.copy_to_draft(
                source_id,
                target_module,
                target_version,
                position=RelativePosition(),
                copy_content=True,
                copy_assignments=True,
            )
        session.add_all.assert_not_called()
        session.flush.assert_not_awaited()

    asyncio.run(run())
