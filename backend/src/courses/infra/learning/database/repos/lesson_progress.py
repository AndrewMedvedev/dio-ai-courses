from uuid import UUID

from sqlalchemy import Select, select, update

from src.courses.domain.learning.entities import LessonProgress
from src.courses.domain.learning.events import LessonProgressUpdated
from src.courses.infra.catalog.database.models import CourseOrm, LessonOrm, ModuleOrm
from src.courses.infra.learning.database.models import (
    CourseProgressOrm,
    LessonProgressOrm,
    ModuleProgressOrm,
)
from src.shared.infra.database.repos.sqlalchemy import SqlAlchemyRepository

from ..mappers import LessonProgressMapper


class SqlLessonProgressRepository(SqlAlchemyRepository[LessonProgress, LessonProgressOrm]):
    model = LessonProgressOrm
    model_mapper = LessonProgressMapper  # pyright: ignore[reportAssignmentType]

    def _by_user(self, user_id: UUID, resource_id: UUID) -> Select[tuple[LessonProgressOrm]]:
        return (
            select(self.model)
            .join(self.model.module_progress)
            .join(ModuleProgressOrm.course_progress)
            .join(LessonOrm, LessonOrm.id == self.model.lesson_id)
            .join(ModuleOrm, ModuleOrm.id == LessonOrm.module_id)
            .where(
                CourseProgressOrm.user_id == user_id,
                CourseProgressOrm.course_id == ModuleOrm.course_id,
                ModuleProgressOrm.module_id == ModuleOrm.id,
                self.model.lesson_id == resource_id,
                self.model.deleted_at.is_(None),
                ModuleProgressOrm.deleted_at.is_(None),
                CourseProgressOrm.deleted_at.is_(None),
                LessonOrm.deleted_at.is_(None),
                ModuleOrm.deleted_at.is_(None),
            )
        )

    async def get_by_user(self, user_id: UUID, resource_id: UUID) -> LessonProgress | None:
        model = await self._session.scalar(self._by_user(user_id, resource_id))
        return None if model is None else self.model_mapper.from_model(model)

    async def exist_by_user(self, user_id: UUID, resource_id: UUID) -> bool:
        return bool(
            await self._session.scalar(select(self._by_user(user_id, resource_id).exists()))
        )

    async def update_from_event(self, event: LessonProgressUpdated) -> None:
        """Обновляет прогресс урока по событию."""
        stmt = (
            update(LessonProgressOrm)
            .where(
                LessonProgressOrm.lesson_id == event.lesson_id,
                LessonProgressOrm.module_progress.has(
                    ModuleProgressOrm.course_progress.has(user_id=event.user_id)
                ),
            )
            .values(**event.progress.model_dump(exclude_none=True))
        )
        await self._session.execute(stmt)

    async def read_course_ownership(
        self,
        uid: UUID,
    ) -> tuple[UUID, UUID] | None:
        stmt = (
            select(
                CourseOrm.id.label("course_id"),
                CourseOrm.creator_id,
            )
            .select_from(self.model)
            .join(ModuleProgressOrm, ModuleProgressOrm.id == self.model.module_progress_id)
            .join(CourseProgressOrm, CourseProgressOrm.id == ModuleProgressOrm.course_progress_id)
            .join(CourseOrm, CourseOrm.id == CourseProgressOrm.course_id)
            .where(self.model.id == uid)
        )

        row = (await self._session.execute(stmt)).one_or_none()

        return (row.course_id, row.creator_id) if row is not None else None
