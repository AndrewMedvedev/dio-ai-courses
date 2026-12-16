from uuid import UUID

from ddf.infra.database.sqlalchemy.repository import SqlAlchemyRepository
from sqlalchemy import ColumnElement, and_, exists, or_, select

from src.courses.domain.assessment.entities import Assignment
from src.courses.domain.assessment.enums import AssignmentStatus, AssignmentType, UnitType
from src.courses.infra.catalog.database.models import CourseVersionOrm, LessonOrm, ModuleOrm

from ..mappers import AssignmentMapper
from ..models import AssignmentOrm, AssignmentVersionOrm


def in_course_units(course_id: UUID) -> ColumnElement[bool]:
    course_version_for_assignment = exists(
        select(CourseVersionOrm.id)
        .where(
            CourseVersionOrm.id == AssignmentOrm.course_version_id,
            CourseVersionOrm.course_id == course_id,
            CourseVersionOrm.deleted_at.is_(None),
        )
        .correlate(AssignmentOrm)
    )
    module_matches = exists(
        select(ModuleOrm.id)
        .where(
            ModuleOrm.id == AssignmentOrm.unit_id,
            ModuleOrm.course_version_id == AssignmentOrm.course_version_id,
            ModuleOrm.deleted_at.is_(None),
        )
        .correlate(AssignmentOrm)
    )
    lesson_matches = exists(
        select(LessonOrm.id)
        .join(ModuleOrm, ModuleOrm.id == LessonOrm.module_id)
        .where(
            LessonOrm.id == AssignmentOrm.unit_id,
            ModuleOrm.course_version_id == AssignmentOrm.course_version_id,
            LessonOrm.deleted_at.is_(None),
            ModuleOrm.deleted_at.is_(None),
        )
        .correlate(AssignmentOrm)
    )
    return and_(
        course_version_for_assignment,
        or_(
            and_(
                AssignmentOrm.unit_type == UnitType.COURSE.value,
                AssignmentOrm.unit_id == course_id,
            ),
            and_(AssignmentOrm.unit_type == UnitType.MODULE.value, module_matches),
            and_(AssignmentOrm.unit_type == UnitType.LESSON.value, lesson_matches),
        ),
    )


class SqlAssignmentRepository(SqlAlchemyRepository[Assignment, AssignmentOrm]):
    model = AssignmentOrm
    data_mapper = AssignmentMapper  # pyright: ignore[reportAssignmentType]

    async def read(self, entity_id: UUID) -> Assignment | None:
        model = await self._session.scalar(
            select(self.model)
            .join(CourseVersionOrm, CourseVersionOrm.id == self.model.course_version_id)
            .where(
                self.model.id == entity_id,
                self.model.deleted_at.is_(None),
                CourseVersionOrm.deleted_at.is_(None),
            )
        )
        return None if model is None else self.data_mapper.from_model(model)

    async def lock_for_update(self, assignment_id: UUID) -> Assignment | None:
        model = await self._session.scalar(
            select(self.model)
            .join(CourseVersionOrm, CourseVersionOrm.id == self.model.course_version_id)
            .where(
                self.model.id == assignment_id,
                self.model.deleted_at.is_(None),
                CourseVersionOrm.deleted_at.is_(None),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return None if model is None else self.data_mapper.from_model(model)

    async def list_ids_for_unit(
        self,
        unit_id: UUID,
        course_id: UUID,
        course_version_id: UUID,
        unit_type: UnitType,
        assignment_type: AssignmentType,
    ) -> list[UUID]:
        has_active_version = exists(
            select(AssignmentVersionOrm.id)
            .where(
                AssignmentVersionOrm.assignment_id == self.model.id,
                AssignmentVersionOrm.deleted_at.is_(None),
            )
            .correlate(self.model)
        )
        stmt = (
            select(self.model.id)
            .join(CourseVersionOrm, CourseVersionOrm.id == self.model.course_version_id)
            .where(
                self.model.unit_id == unit_id,
                self.model.course_version_id == course_version_id,
                self.model.unit_type == unit_type.value,
                self.model.type == assignment_type.value,
                self.model.status == AssignmentStatus.PUBLISHED.value,
                self.model.deleted_at.is_(None),
                CourseVersionOrm.deleted_at.is_(None),
                in_course_units(course_id),
                has_active_version,
            )
        )
        return list((await self._session.scalars(stmt)).all())
