from uuid import UUID

from sqlalchemy import ColumnElement, case, select

from src.courses.domain.assessment.enums import UnitType
from src.courses.infra.catalog.database.models import LessonOrm, ModuleOrm

from .models import AssignmentOrm


def assignment_course_version_id() -> ColumnElement[UUID | None]:
    module_version = (
        select(ModuleOrm.course_version_id)
        .where(
            ModuleOrm.id == AssignmentOrm.unit_id,
            ModuleOrm.deleted_at.is_(None),
        )
        .correlate(AssignmentOrm)
        .scalar_subquery()
    )

    lesson_version = (
        select(ModuleOrm.course_version_id)
        .join(LessonOrm, LessonOrm.module_id == ModuleOrm.id)
        .where(
            LessonOrm.id == AssignmentOrm.unit_id,
            LessonOrm.deleted_at.is_(None),
            ModuleOrm.deleted_at.is_(None),
        )
        .correlate(AssignmentOrm)
        .scalar_subquery()
    )

    return case(
        (
            AssignmentOrm.unit_type == UnitType.COURSE_VERSION.value,
            AssignmentOrm.unit_id,
        ),
        (
            AssignmentOrm.unit_type == UnitType.MODULE.value,
            module_version,
        ),
        (
            AssignmentOrm.unit_type == UnitType.LESSON.value,
            lesson_version,
        ),
    )
