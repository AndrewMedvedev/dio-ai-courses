from typing import Any

import logging
from uuid import UUID

from ddf.application.exceptions import NotFoundError
from ddf.infra.database.sqlalchemy import SqlAlchemyRepository
from sqlalchemy import ColumnElement, String, case, exists, func, select
from sqlalchemy.dialects.postgresql import array

from src.courses.application.catalog.dtos.basic import BasicInfoDTO, ModuleBasicInfoDTO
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

    async def find_rank_bounds(
        self,
        course_version_id: UUID,
        *,
        before_id: UUID | None = None,
        after_id: UUID | None = None,
        exclude_id: UUID | None = None,
    ) -> tuple[str | None, str | None]:
        if before_id is not None and after_id is not None:
            raise ValueError("Only one of before_id or after_id can be provided.")

        anchor_id = before_id or after_id

        if anchor_id is not None and anchor_id == exclude_id:
            raise ValueError("A module cannot be positioned relative to itself.")

        stmt = (
            select(
                self.model.id,
                self.model.rank,
            )
            .where(self.model.course_version_id == course_version_id)
            .order_by(
                self.model.rank,
                self.model.id,
            )
        )

        if exclude_id is not None:
            stmt = stmt.where(
                self.model.id != exclude_id,
            )

        rows = tuple((await self._session.execute(stmt)).all())

        if anchor_id is None:
            return (
                rows[-1].rank if rows else None,
                None,
            )

        anchor_index = next(
            (index for index, row in enumerate(rows) if row.id == anchor_id),
            None,
        )

        if anchor_index is None:
            raise NotFoundError(
                f"Module position anchor {anchor_id} not found in course {course_version_id}."
            )

        if before_id is not None:
            return (
                rows[anchor_index - 1].rank if anchor_index > 0 else None,
                rows[anchor_index].rank,
            )

        return (
            rows[anchor_index].rank,
            rows[anchor_index + 1].rank if anchor_index + 1 < len(rows) else None,
        )

    async def lock_courses(
        self,
        course_ids: set[UUID],
    ) -> None:
        if not course_ids:
            return

        ordered_ids = sorted(course_ids, key=str)

        locked_ids = set(
            await self._session.scalars(
                select(CourseOrm.id)
                .where(CourseOrm.id.in_(ordered_ids))
                .order_by(CourseOrm.id)
                .with_for_update()
            )
        )

        missing_ids = set(course_ids) - locked_ids

        if missing_ids:
            missing = ", ".join(sorted(map(str, missing_ids)))
            raise NotFoundError(f"Courses do not exist: {missing}")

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
