from uuid import UUID

from ddf.infra.database.sqlalchemy.repository import SqlAlchemyRepository
from sqlalchemy import ColumnElement, and_, or_, select

from src.courses.domain.assessment.entities import Assignment
from src.courses.domain.assessment.enums import (
    AssignmentStatus,
    AssignmentType,
    UnitType,
)
from src.courses.infra.catalog.database.models import LessonOrm, ModuleOrm

from ..mappers import (
    AssignmentMapper,
)
from ..models import (
    AssignmentOrm,
    AssignmentVersionOrm,
)


def in_course_units(course_id: UUID) -> ColumnElement[bool]:
    modules = select(ModuleOrm.id).where(
        ModuleOrm.course_id == course_id, ModuleOrm.deleted_at.is_(None)
    )
    lessons = select(LessonOrm.id).where(
        LessonOrm.module_id.in_(modules), LessonOrm.deleted_at.is_(None)
    )
    return or_(
        and_(AssignmentOrm.unit_type == UnitType.COURSE.value, AssignmentOrm.unit_id == course_id),
        and_(AssignmentOrm.unit_type == UnitType.MODULE.value, AssignmentOrm.unit_id.in_(modules)),
        and_(AssignmentOrm.unit_type == UnitType.LESSON.value, AssignmentOrm.unit_id.in_(lessons)),
    )


class SqlAssignmentRepository(SqlAlchemyRepository[Assignment, AssignmentOrm]):
    model = AssignmentOrm
    data_mapper = AssignmentMapper  # pyright: ignore[reportAssignmentType]

    async def list_ids_for_unit(
        self,
        unit_id: UUID,
        course_version: int,
        assignment_type: AssignmentType,
    ) -> list[UUID]:
        stmt = select(self.model.id).where(
            self.model.unit_id == unit_id,
            self.model.type == assignment_type,
            self.model.deleted_at.is_(None),
        )

        has_version = (
            select(AssignmentVersionOrm.id)
            .where(
                AssignmentVersionOrm.assignment_id == self.model.id,
                AssignmentVersionOrm.version == course_version,
                AssignmentVersionOrm.deleted_at.is_(None),
            )
            .exists()
        )
        stmt = stmt.where(
            self.model.status == AssignmentStatus.PUBLISHED.value,
            has_version,
        )

        return list((await self._session.scalars(stmt)).all())
