from typing import Any

import logging
from copy import deepcopy
from uuid import UUID, uuid4

from ddf.application.exceptions import NotFoundError
from ddf.infra.database.sqlalchemy import SqlAlchemyRepository
from sqlalchemy import ColumnElement, String, and_, case, exists, func, select
from sqlalchemy.dialects.postgresql import array

from src.courses.application.catalog.dtos.basic import (
    BasicInfoDTO,
    LearningModuleDTO,
    LessonBasicInfoDTO,
    ModuleBasicInfoDTO,
)
from src.courses.application.catalog.dtos.module import CopyModuleDTO
from src.courses.domain.assessment.enums import AssignmentStatus, AssignmentType, UnitType
from src.courses.domain.catalog.entities import Module
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.domain.catalog.ranking import rank_between
from src.courses.infra.assessment.database.models import AssignmentOrm, AssignmentVersionOrm
from src.courses.infra.learning.database.models import (
    LessonProgressOrm,
    LessonTheorySessionOrm,
    ModuleProgressOrm,
)

from ..mappers import LessonMapper, ModuleMapper
from ..models import CourseOrm, CourseVersionOrm, LessonOrm, ModuleOrm
from .lesson import SqlLessonRepository
from .material_copy import copy_unit_assignments

logger = logging.getLogger(__name__)


class SqlModuleRepository(SqlAlchemyRepository[Module, ModuleOrm]):
    model = ModuleOrm
    data_mapper = ModuleMapper

    async def exists(self, uid: UUID) -> bool:
        stmt = select(exists().where(self.model.id == uid))
        return bool(await self._session.scalar(stmt))

    async def find_rank_bounds(
        self,
        course_id: UUID,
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
                self.model.deleted_at,
            )
            .where(
                self.model.course_version_id == course_id,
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
                f"Module position anchor {anchor_id} not found in course {course_id}."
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

    async def read_active_for_update(self, module_id: UUID) -> Module | None:
        stmt = (
            select(ModuleOrm)
            .join(CourseVersionOrm, CourseVersionOrm.id == ModuleOrm.course_version_id)
            .join(CourseOrm, CourseOrm.id == CourseVersionOrm.course_id)
            .where(
                ModuleOrm.id == module_id,
                ModuleOrm.deleted_at.is_(None),
                CourseVersionOrm.deleted_at.is_(None),
                CourseOrm.deleted_at.is_(None),
            )
            .with_for_update(of=ModuleOrm)
            .execution_options(populate_existing=True)
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return None if model is None else self.data_mapper.from_model(model)

    async def lock_module(self, module_id: UUID) -> None:
        stmt = (
            select(ModuleOrm.id)
            .where(ModuleOrm.id == module_id, ModuleOrm.deleted_at.is_(None))
            .with_for_update()
        )
        if await self._session.scalar(stmt) is None:
            raise NotFoundError(f"Module with id {module_id} not found")

    async def copy_to_draft(
        self,
        source_module_id: UUID,
        target_version_id: UUID,
        *,
        dto: CopyModuleDTO,
        copy_content: bool,
        copy_assignments: bool,
    ) -> Module:
        source_context = await self._session.execute(
            select(ModuleOrm, CourseVersionOrm.id, CourseVersionOrm.status)
            .join(CourseVersionOrm, CourseVersionOrm.id == ModuleOrm.course_version_id)
            .where(
                ModuleOrm.id == source_module_id,
                ModuleOrm.deleted_at.is_(None),
                CourseVersionOrm.deleted_at.is_(None),
            )
        )
        source_row = source_context.one_or_none()
        target_status = await self._session.scalar(
            select(CourseVersionOrm.status).where(
                CourseVersionOrm.id == target_version_id,
                CourseVersionOrm.deleted_at.is_(None),
            )
        )
        if source_row is None or target_status is None:
            raise NotFoundError("Source module or target version not found")
        source_module, source_version_id, source_status = source_row
        if target_status != CourseVersionStatus.DRAFT.value:
            raise ValueError("Target course version must be a draft")
        source_draft = source_status == CourseVersionStatus.DRAFT.value
        if source_status not in {
            CourseVersionStatus.PUBLISHED.value,
            CourseVersionStatus.ARCHIVED.value,
            CourseVersionStatus.DRAFT.value,
        }:
            raise ValueError("Source course version cannot be copied")
        if source_draft and source_version_id != target_version_id:
            raise ValueError("Draft material can only be duplicated within its own version")

        locked_source = await self._session.scalar(
            select(ModuleOrm.id)
            .where(ModuleOrm.id == source_module_id, ModuleOrm.deleted_at.is_(None))
            .with_for_update()
        )
        if locked_source is None:
            raise NotFoundError("Source module no longer exists")
        before, after = await self.find_rank_bounds(
            target_version_id,
            before_id=dto.position.before_id,
            after_id=dto.position.after_id,
        )
        new_module_id = uuid4()
        copied_module = ModuleOrm(
            id=new_module_id,
            course_version_id=target_version_id,
            title=source_module.title,
            description=source_module.description,
            rank=rank_between(before, after),
            learning_objectives=deepcopy(source_module.learning_objectives),
        )
        pending: list[object] = [copied_module]
        lesson_mapping: dict[tuple[str, UUID], UUID] = {}
        copied_lessons: list[LessonOrm] = []
        if dto.copy_lessons:
            source_lessons = list(
                (
                    await self._session.scalars(
                        select(LessonOrm)
                        .where(
                            LessonOrm.module_id == source_module_id,
                            LessonOrm.deleted_at.is_(None),
                        )
                        .order_by(LessonOrm.rank, LessonOrm.id)
                    )
                ).all()
            )
            for source_lesson in source_lessons:
                lesson_id = uuid4()
                lesson_mapping[(UnitType.LESSON.value, source_lesson.id)] = lesson_id
                copied_lessons.append(
                    LessonOrm(
                        id=lesson_id,
                        module_id=new_module_id,
                        title=source_lesson.title,
                        description=source_lesson.description,
                        rank=source_lesson.rank,
                        learning_objectives=deepcopy(source_lesson.learning_objectives),
                        estimated_time_minutes=source_lesson.estimated_time_minutes,
                        content_blocks=deepcopy(source_lesson.content_blocks)
                        if copy_content
                        else [],
                    )
                )
            pending.extend(copied_lessons)
        if copy_assignments:
            unit_mapping = {(UnitType.MODULE.value, source_module_id): new_module_id}
            unit_mapping.update(lesson_mapping)
            pending.extend(
                await copy_unit_assignments(
                    self._session,
                    source_version_id,
                    target_version_id,
                    unit_mapping,
                    source_is_draft=source_draft,
                )
            )
        self._session.add_all(pending)
        await self._session.flush()
        copied = self.data_mapper.from_model(copied_module)
        copied.lessons = [LessonMapper.from_model(row) for row in copied_lessons]
        return copied

    async def has_delete_dependencies(self, module_id: UUID) -> bool:
        lesson_ids = select(LessonOrm.id).where(LessonOrm.module_id == module_id)
        dependencies = (
            exists().where(
                AssignmentOrm.unit_id == module_id,
                AssignmentOrm.unit_type == UnitType.MODULE.value,
            )
            | exists().where(
                AssignmentOrm.unit_id.in_(lesson_ids),
                AssignmentOrm.unit_type == UnitType.LESSON.value,
            )
            | exists().where(ModuleProgressOrm.module_id == module_id)
            | exists().where(LessonProgressOrm.lesson_id.in_(lesson_ids))
            | exists().where(LessonTheorySessionOrm.lesson_id.in_(lesson_ids))
        )
        return bool(await self._session.scalar(select(dependencies)))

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
            .where(
                LessonOrm.module_id == module_id,
                LessonOrm.deleted_at.is_(None),
            )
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
                AssignmentOrm.course_version_id == ModuleOrm.course_version_id,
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

    async def select_learning_structure_by_version(
        self, version_id: UUID
    ) -> list[LearningModuleDTO]:
        stmt = (
            select(
                ModuleOrm.id.label("module_id"),
                ModuleOrm.title.label("module_title"),
                ModuleOrm.description.label("module_description"),
                ModuleOrm.rank.label("module_rank"),
                ModuleOrm.learning_objectives.label("module_learning_objectives"),
                self._assignment_types().label("module_assignment_types"),
                LessonOrm.id.label("lesson_id"),
                LessonOrm.title.label("lesson_title"),
                LessonOrm.description.label("lesson_description"),
                LessonOrm.rank.label("lesson_rank"),
                LessonOrm.learning_objectives.label("lesson_learning_objectives"),
                LessonOrm.estimated_time_minutes.label("lesson_estimated_time_minutes"),
                SqlLessonRepository._assignment_types().label("lesson_assignment_types"),
            )
            .select_from(ModuleOrm)
            .join(CourseVersionOrm, CourseVersionOrm.id == ModuleOrm.course_version_id)
            .join(CourseOrm, CourseOrm.id == CourseVersionOrm.course_id)
            .outerjoin(
                LessonOrm,
                and_(
                    LessonOrm.module_id == ModuleOrm.id,
                    LessonOrm.deleted_at.is_(None),
                ),
            )
            .where(
                ModuleOrm.course_version_id == version_id,
                ModuleOrm.deleted_at.is_(None),
                CourseVersionOrm.deleted_at.is_(None),
                CourseOrm.deleted_at.is_(None),
            )
            .order_by(ModuleOrm.rank, ModuleOrm.id, LessonOrm.rank, LessonOrm.id)
        )
        rows = (await self._session.execute(stmt)).all()
        programs: dict[UUID, LearningModuleDTO] = {}
        for row in rows:
            module = programs.get(row.module_id)
            if module is None:
                module = LearningModuleDTO(
                    id=row.module_id,
                    title=row.module_title,
                    description=row.module_description,
                    rank=row.module_rank,
                    learning_objectives=row.module_learning_objectives,
                    lessons=[],
                    assignment_types=row.module_assignment_types,
                )
                programs[row.module_id] = module
            if row.lesson_id is not None:
                module.lessons.append(
                    LessonBasicInfoDTO(
                        id=row.lesson_id,
                        title=row.lesson_title,
                        description=row.lesson_description,
                        rank=row.lesson_rank,
                        learning_objectives=row.lesson_learning_objectives,
                        estimated_time_minutes=row.lesson_estimated_time_minutes,
                        assignment_types=row.lesson_assignment_types,
                    )
                )
        return list(programs.values())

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

    async def read_course_organization_id(self, uid: UUID) -> UUID | None:
        stmt = (
            select(CourseOrm.organization_id)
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
