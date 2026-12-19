from typing import Any

import logging
from uuid import UUID

from ddf.infra.database.sqlalchemy import SqlAlchemyRepository
from sqlalchemy import ColumnElement, String, case, exists, func, select, update
from sqlalchemy.dialects.postgresql import array

from src.courses.application.catalog.dtos.basic import BasicInfoDTO, ModuleBasicInfoDTO
from src.courses.application.catalog.positioning import RankedEntity
from src.courses.domain.assessment.enums import AssignmentStatus, AssignmentType, UnitType
from src.courses.domain.catalog.entities import (
    Module,
)
from src.courses.infra.assessment.database.models import AssignmentOrm, AssignmentVersionOrm

from ..mappers import (
    ModuleMapper,
)
from ..models import CourseOrm, CourseVersionOrm, LessonOrm, ModuleOrm

logger = logging.getLogger(__name__)


class SqlModuleRepository(SqlAlchemyRepository[Module, ModuleOrm]):
    model = ModuleOrm
    data_mapper = ModuleMapper

    async def exists(self, uid: UUID) -> bool:
        stmt = select(exists().where(self.model.id == uid))
        return bool(await self._session.scalar(stmt))

    async def list_positions(self, course_version_id: UUID) -> list[RankedEntity]:
        stmt = (
            select(self.model.id, self.model.rank, self.model.deleted_at)
            .where(self.model.course_version_id == course_version_id)
            .order_by(self.model.rank, self.model.id)
        )
        rows = await self._session.execute(stmt)
        return [RankedEntity(*row) for row in rows]

    async def move(self, module: Module, target_version_id: UUID, rank: str) -> Module | None:
        stmt = (
            update(ModuleOrm)
            .where(
                ModuleOrm.id == module.id,
                ModuleOrm.course_version_id == module.course_version_id,
                ModuleOrm.rank == module.rank,
                ModuleOrm.deleted_at.is_(None),
            )
            .values(course_version_id=target_version_id, rank=rank)
            .returning(ModuleOrm)
        )
        model = await self._session.scalar(stmt)
        return None if model is None else self.data_mapper.from_model(model)

    async def select_lessons_by_id_module(self, module_id: UUID) -> list[BasicInfoDTO]:
        lessons_stmt = (
            select(
                LessonOrm.id,
                LessonOrm.title,
                LessonOrm.rank,
            )
            .where(LessonOrm.module_id == module_id)
            .order_by(
                LessonOrm.rank,
                LessonOrm.id,
            )
        )

        lessons_result = await self._session.execute(lessons_stmt)

        return [
            BasicInfoDTO(
                id=row.id,
                title=row.title,
                rank=row.rank,
            )
            for row in lessons_result.all()
        ]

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
                AssignmentOrm.unit_type == UnitType.MODULE.value,
                AssignmentOrm.unit_id == ModuleOrm.id,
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
            .correlate(ModuleOrm, CourseVersionOrm)
            .scalar_subquery()
            .label("assignment_types")
        )

    async def get_by_id_basic_info(self, uid: UUID) -> ModuleBasicInfoDTO | None:
        """Получает by id basic info, чтобы вызывающий код работал через единый интерфейс."""
        stmt = (
            select(
                self.model.id,
                self.model.title,
                self.model.description,
                self.model.rank,
                self.model.learning_objectives,
                self._assignment_types(),
            )
            .select_from(ModuleOrm)
            .join(CourseVersionOrm, CourseVersionOrm.id == ModuleOrm.course_version_id)
            .join(CourseOrm, CourseOrm.id == CourseVersionOrm.course_id)
            .where(
                ModuleOrm.id == uid,
                ModuleOrm.deleted_at.is_(None),
                CourseVersionOrm.deleted_at.is_(None),
                CourseOrm.deleted_at.is_(None),
            )
        )

        result = await self._session.execute(stmt)
        row = result.one_or_none()

        if row is None:
            return None
        lessons = await self.select_lessons_by_id_module(module_id=uid)

        return self.data_mapper.basic_info_mapper(row, lessons)  # type: ignore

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
            .join(CourseVersionOrm, CourseVersionOrm.id == self.model.course_version_id)
            .join(CourseOrm, CourseOrm.id == CourseVersionOrm.course_id)
            .where(
                self.model.id == uid,
                self.model.deleted_at.is_(None),
                CourseVersionOrm.deleted_at.is_(None),
                CourseOrm.deleted_at.is_(None),
            )
        )

        row = (await self._session.execute(stmt)).one_or_none()

        return (row.course_id, row.creator_id, row.course_version_id) if row is not None else None

    async def read_assignment_context(self, uid: UUID) -> dict[str, Any] | None:

        module = (
            (
                await self._session.execute(
                    select(
                        self.model.title,
                        self.model.description,
                        self.model.learning_objectives,
                    ).where(self.model.id == uid)
                )
            )
            .mappings()
            .one_or_none()
        )
        if module is None:
            return None

        lessons_stmt = (
            select(
                LessonOrm.title,
                LessonOrm.description,
                LessonOrm.learning_objectives,
                LessonOrm.estimated_time_minutes,
            )
            .where(LessonOrm.module_id == uid, LessonOrm.deleted_at.is_(None))
            .order_by(LessonOrm.rank, LessonOrm.id)
        )
        lessons = (await self._session.execute(lessons_stmt)).mappings()

        return {
            "module": dict(module),
            "lessons": [dict(lesson) for lesson in lessons],
        }

    async def read_course_organization_id(self, uid: UUID) -> UUID | None:
        stmt = (
            select(CourseOrm.organization_id)
            .select_from(self.model)
            .join(
                CourseVersionOrm,
                CourseVersionOrm.id == self.model.course_version_id,
            )
            .join(CourseOrm, CourseOrm.id == CourseVersionOrm.course_id)
            .where(
                self.model.id == uid,
                self.model.deleted_at.is_(None),
                CourseVersionOrm.deleted_at.is_(None),
                CourseOrm.deleted_at.is_(None),
            )
        )

        return await self._session.scalar(stmt)
