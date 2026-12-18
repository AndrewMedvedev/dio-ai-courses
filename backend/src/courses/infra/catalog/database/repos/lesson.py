from typing import Any

import logging
from uuid import UUID

from ddf.application.exceptions import NotFoundError
from ddf.infra.database.sqlalchemy import SqlAlchemyRepository
from sqlalchemy import ColumnElement, String, case, exists, func, select
from sqlalchemy.dialects.postgresql import array

from src.courses.application.catalog.dtos.basic import LessonBasicInfoDTO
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

    async def find_rank_bounds(
        self,
        module_id: UUID,
        *,
        before_id: UUID | None = None,
        after_id: UUID | None = None,
        exclude_id: UUID | None = None,
    ) -> tuple[str | None, str | None]:
        if before_id is not None and after_id is not None:
            raise ValueError("Only one of before_id or after_id can be provided.")

        anchor_id = before_id or after_id

        if anchor_id is not None and anchor_id == exclude_id:
            raise ValueError("A lesson cannot be positioned relative to itself.")

        stmt = (
            select(
                self.model.id,
                self.model.rank,
                self.model.deleted_at,
            )
            .where(
                self.model.module_id == module_id,
            )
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
            (
                index
                for index, row in enumerate(rows)
                if row.id == anchor_id and getattr(row, "deleted_at", None) is None
            ),
            None,
        )

        if anchor_index is None:
            raise NotFoundError(
                f"Lesson position anchor {anchor_id} not found in module {module_id}."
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

    async def lock_modules(
        self,
        module_ids: set[UUID],
    ) -> None:
        if not module_ids:
            return

        ordered_ids = sorted(module_ids, key=str)

        locked_ids = set(
            await self._session.scalars(
                select(ModuleOrm.id)
                .where(ModuleOrm.id.in_(ordered_ids))
                .order_by(ModuleOrm.id)
                .with_for_update()
            )
        )

        missing_ids = set(module_ids) - locked_ids

        if missing_ids:
            missing = ", ".join(sorted(map(str, missing_ids)))
            raise NotFoundError(f"Modules do not exist: {missing}")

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

    async def read_active_for_update(self, lesson_id: UUID) -> Lesson | None:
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
            .with_for_update(of=LessonOrm)
            .execution_options(populate_existing=True)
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

    async def read_previous_lesson_id(
        self,
        course_id: UUID,
        lesson_id: UUID,
    ) -> UUID | None:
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
                ModuleOrm.course_version_id == course_id,
                ModuleOrm.deleted_at.is_(None),
                LessonOrm.deleted_at.is_(None),
            )
            .subquery()
        )
        row = (
            await self._session.execute(
                select(ordered.c.previous_id).where(ordered.c.lesson_id == lesson_id)
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError("Lesson not found in course")
        return row.previous_id
