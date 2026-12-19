from datetime import UTC, datetime
from uuid import uuid4

from src.courses.domain.assessment.entities import Assignment
from src.courses.domain.assessment.enums import (
    AssignmentSource,
    AssignmentStatus,
    AssignmentType,
    UnitType,
)
from src.courses.domain.catalog.entities import Lesson, Module
from src.courses.domain.enrollment.entities import Member
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.infra.assessment.database.mappers import AssignmentMapper
from src.courses.infra.catalog.database.mappers import LessonMapper, ModuleMapper
from src.courses.infra.enrollment.database.mappers import MemberMapper


def test_material_mappers_round_trip_parent_ids_and_nested_json() -> None:
    now = datetime.now(UTC)
    module_id = uuid4()
    lesson = Lesson(
        id=uuid4(),
        created_at=now,
        updated_at=now,
        module_id=module_id,
        title="Lesson",
        description="Description",
        rank="a",
        learning_objectives=["objective"],
        content_blocks=[{"type": "text", "data": {"value": "body"}}],
        estimated_time_minutes=12,
    )
    restored_lesson = LessonMapper.from_model(LessonMapper.to_model(lesson))
    assert restored_lesson.id == lesson.id
    assert restored_lesson.module_id == module_id
    assert restored_lesson.content_blocks == lesson.content_blocks

    module = Module(
        id=module_id,
        created_at=now,
        updated_at=now,
        course_version_id=uuid4(),
        title="Module",
        description="Description",
        rank="a",
        learning_objectives=["objective"],
    )
    restored_module = ModuleMapper.from_model(ModuleMapper.to_model(module))
    assert restored_module.id == module.id
    assert restored_module.course_version_id == module.course_version_id
    assert restored_module.learning_objectives == module.learning_objectives


def test_member_and_assignment_mappers_round_trip_version_context() -> None:
    now = datetime.now(UTC)
    version_id = uuid4()
    member = Member(
        id=uuid4(),
        created_at=now,
        updated_at=now,
        role=MemberRole.STUDENT,
        course_id=uuid4(),
        user_id=uuid4(),
        course_version_id=version_id,
    )
    restored_member = MemberMapper.from_model(MemberMapper.to_model(member))
    assert restored_member.id == member.id
    assert restored_member.course_id == member.course_id
    assert restored_member.course_version_id == version_id

    manager = Member(
        id=uuid4(),
        created_at=now,
        updated_at=now,
        role=MemberRole.TEACHER,
        course_id=member.course_id,
        user_id=uuid4(),
        course_version_id=None,
    )
    restored_manager = MemberMapper.from_model(MemberMapper.to_model(manager))
    assert restored_manager.role is MemberRole.TEACHER
    assert restored_manager.course_version_id is None

    assignment = Assignment(
        id=uuid4(),
        created_at=now,
        updated_at=now,
        course_version_id=version_id,
        type=AssignmentType.PRACTICE,
        source=AssignmentSource.TEACHER,
        status=AssignmentStatus.PUBLISHED,
        unit_type=UnitType.LESSON,
        unit_id=uuid4(),
    )
    restored_assignment = AssignmentMapper.from_model(AssignmentMapper.to_model(assignment))
    assert restored_assignment.id == assignment.id
    assert restored_assignment.course_version_id == version_id
    assert restored_assignment.unit_type is UnitType.LESSON
    assert restored_assignment.unit_id == assignment.unit_id
    assert restored_assignment.status is AssignmentStatus.PUBLISHED
