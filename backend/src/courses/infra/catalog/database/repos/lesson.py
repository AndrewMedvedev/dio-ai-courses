from typing import Any

import logging
from uuid import UUID

from ddf.infra.database.sqlalchemy import SqlAlchemyRepository
from sqlalchemy import ColumnElement, String, case, exists, func, select
from sqlalchemy.dialects.postgresql import array

from src.courses.application.catalog.dtos.basic import LessonBasicInfoDTO
from src.courses.application.catalog.positioning import RankedEntity
from src.courses.domain.assessment.enums import AssignmentStatus, AssignmentType, UnitType
from src.courses.domain.catalog.entities import Lesson
from src.courses.infra.assessment.database.models import AssignmentOrm, AssignmentVersionOrm
from src.courses.infra.learning.database.models import LessonProgressOrm, LessonTheorySessionOrm

from ..mappers import (
    LessonMapper,
)
from ..models import CourseOrm, CourseVersionOrm, LessonOrm, ModuleOrm

logger = logging.getLogger(__name__)


class SqlLessonRepository(SqlAlchemyRepository[Lesson, LessonOrm]):
    model = LessonOrm
    data_mapper = LessonMapper

    async def exists(self, uid: UUID) -> bool:
        stmt = select(exists().where(self.model.id == uid))
        return bool(await self._session.scalar(stmt))

    async def list_positions(self, module_id: UUID) -> list[RankedEntity]:
        stmt = (
            select(self.model.id, self.model.rank, self.model.deleted_at)
            .where(self.model.module_id == module_id)
            .order_by(self.model.rank, self.model.id)
        )
        rows = await self._session.execute(stmt)
        return [RankedEntity(*row) for row in rows]

    async def get_content_blocks_by_id(self, lesson_id: UUID) -> list[dict[str, Any]] | None:
        stmt = (
            select(self.model.content_blocks)
            .select_from(LessonOrm)
            .join(ModuleOrm, ModuleOrm.id == LessonOrm.module_id)
            .join(CourseVersionOrm, CourseVersionOrm.id == ModuleOrm.course_version_id)
            .join(CourseOrm, CourseOrm.id == CourseVersionOrm.course_id)
            .where(
                LessonOrm.id == lesson_id,
                LessonOrm.deleted_at.is_(None),
                ModuleOrm.deleted_at.is_(None),
                CourseVersionOrm.deleted_at.is_(None),
                CourseOrm.deleted_at.is_(None),
            )
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def read_active(self, lesson_id: UUID) -> Lesson | None:
        stmt = (
            select(LessonOrm)
            .join(ModuleOrm, ModuleOrm.id == LessonOrm.module_id)
            .join(CourseVersionOrm, CourseVersionOrm.id == ModuleOrm.course_version_id)
            .join(CourseOrm, CourseOrm.id == CourseVersionOrm.course_id)
            .where(
                LessonOrm.id == lesson_id,
                LessonOrm.deleted_at.is_(None),
                ModuleOrm.deleted_at.is_(None),
                CourseVersionOrm.deleted_at.is_(None),
                CourseOrm.deleted_at.is_(None),
            )
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return None if model is None else self.data_mapper.from_model(model)

    async def has_delete_dependencies(self, lesson_id: UUID) -> bool:
        assignment_exists = exists().where(
            AssignmentOrm.unit_id == lesson_id,
            AssignmentOrm.unit_type == UnitType.LESSON.value,
        )
        progress_exists = exists().where(LessonProgressOrm.lesson_id == lesson_id)
        session_exists = exists().where(LessonTheorySessionOrm.lesson_id == lesson_id)
        stmt = select(assignment_exists | progress_exists | session_exists)
        return bool(await self._session.scalar(stmt))

    @staticmethod
    def _assignment_types() -> ColumnElement[list[str]]:
        settings = CourseVersionOrm.assignment_settings

        return (
            select(
                func.coalesce(
                    func.array_agg(AssignmentOrm.type.distinct()),
                    array([], type_=String),
                )
            )
            .select_from(AssignmentOrm)
            .join(AssignmentVersionOrm, AssignmentVersionOrm.assignment_id == AssignmentOrm.id)
            .where(
                AssignmentOrm.unit_type == UnitType.LESSON.value,
                AssignmentOrm.unit_id == LessonOrm.id,
                AssignmentOrm.status == AssignmentStatus.PUBLISHED.value,
                AssignmentOrm.deleted_at.is_(None),
                AssignmentVersionOrm.version
                == select(func.max(AssignmentVersionOrm.version))
                .where(
                    AssignmentVersionOrm.assignment_id == AssignmentOrm.id,
                    AssignmentVersionOrm.deleted_at.is_(None),
                )
                .correlate(AssignmentOrm)
                .scalar_subquery(),
                AssignmentVersionOrm.deleted_at.is_(None),
                case(
                    (
                        AssignmentOrm.type == AssignmentType.PRACTICE.value,
                        func.coalesce(settings["practice_enabled"].as_boolean(), True),
                    ),
                    (
                        AssignmentOrm.type == AssignmentType.TEST.value,
                        func.coalesce(settings["tests_enabled"].as_boolean(), True),
                    ),
                    else_=False,
                ),
            )
            .correlate(LessonOrm, ModuleOrm, CourseVersionOrm)
            .scalar_subquery()
            .label("assignment_types")
        )

    async def get_by_id_basic_info(self, uid: UUID) -> LessonBasicInfoDTO | None:
        stmt = (
            select(
                self.model.id,
                self.model.title,
                self.model.description,
                self.model.rank,
                self.model.learning_objectives,
                self.model.estimated_time_minutes,
                self._assignment_types(),
            )
            .select_from(LessonOrm)
            .join(ModuleOrm, ModuleOrm.id == LessonOrm.module_id)
            .join(CourseVersionOrm, CourseVersionOrm.id == ModuleOrm.course_version_id)
            .join(CourseOrm, CourseOrm.id == CourseVersionOrm.course_id)
            .where(
                LessonOrm.id == uid,
                LessonOrm.deleted_at.is_(None),
                ModuleOrm.deleted_at.is_(None),
                CourseVersionOrm.deleted_at.is_(None),
                CourseOrm.deleted_at.is_(None),
            )
        )

        result = await self._session.execute(stmt)
        model = result.one_or_none()
        return None if model is None else self.data_mapper.basic_info_mapper(model)  # type: ignore

    async def read_course_organization_id(self, uid: UUID) -> UUID | None:
        stmt = (
            select(CourseOrm.organization_id)
            .select_from(LessonOrm)
            .join(ModuleOrm, ModuleOrm.id == LessonOrm.module_id)
            .join(CourseVersionOrm, CourseVersionOrm.id == ModuleOrm.course_version_id)
            .join(CourseOrm, CourseOrm.id == CourseVersionOrm.course_id)
            .where(
                LessonOrm.id == uid,
                LessonOrm.deleted_at.is_(None),
                ModuleOrm.deleted_at.is_(None),
                CourseVersionOrm.deleted_at.is_(None),
                CourseOrm.deleted_at.is_(None),
            )
        )
        return await self._session.scalar(stmt)

    async def read_course_ownership(
        self,
        uid: UUID,
    ) -> tuple[UUID, UUID, UUID] | None:
        stmt = (
            select(
                CourseOrm.id.label("course_id"),
                CourseOrm.creator_id,
                CourseVersionOrm.id.label("course_version_id"),
            )
            .select_from(self.model)
            .join(ModuleOrm, ModuleOrm.id == self.model.module_id)
            .join(CourseVersionOrm, CourseVersionOrm.id == ModuleOrm.course_version_id)
            .join(CourseOrm, CourseOrm.id == CourseVersionOrm.course_id)
            .where(
                self.model.id == uid,
                self.model.deleted_at.is_(None),
                ModuleOrm.deleted_at.is_(None),
                CourseVersionOrm.deleted_at.is_(None),
                CourseOrm.deleted_at.is_(None),
            )
        )

        row = (await self._session.execute(stmt)).one_or_none()

        return (row.course_id, row.creator_id, row.course_version_id) if row is not None else None

    async def read_assignment_context(self, uid: UUID) -> dict[str, Any] | None:
        stmt = select(self.model.content_blocks).where(
            self.model.id == uid,
            self.model.deleted_at.is_(None),
        )
        blocks = (await self._session.execute(stmt)).scalar_one_or_none()
        if blocks is None:
            return None
        return {"theory": blocks}

    async def read_lesson_position(
        self,
        course_version_id: UUID,
        lesson_id: UUID,
    ) -> tuple[UUID, UUID | None] | None:
        ordered = (
            select(
                LessonOrm.id.label("lesson_id"),
                func.lag(LessonOrm.id)
                .over(order_by=(ModuleOrm.rank, ModuleOrm.id, LessonOrm.rank, LessonOrm.id))
                .label("previous_id"),
            )
            .select_from(LessonOrm)
            .join(ModuleOrm, ModuleOrm.id == LessonOrm.module_id)
            .where(
                ModuleOrm.course_version_id == course_version_id,
                ModuleOrm.deleted_at.is_(None),
                LessonOrm.deleted_at.is_(None),
            )
            .subquery()
        )
        row = (
            await self._session.execute(
                select(ordered).where(ordered.c.lesson_id == lesson_id)
            )
        ).one_or_none()
        return None if row is None else (row.lesson_id, row.previous_id)
