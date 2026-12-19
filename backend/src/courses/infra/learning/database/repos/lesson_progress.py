from uuid import UUID

from ddf.infra.database.sqlalchemy import SqlAlchemyRepository
from sqlalchemy import Select, select

from src.courses.domain.enrollment.vo import MemberRole
from src.courses.domain.learning.entities import LessonProgress
from src.courses.infra.catalog.database.models import CourseOrm, LessonOrm, ModuleOrm
from src.courses.infra.enrollment.database.models import MemberOrm
from src.courses.infra.learning.database.models import (
    CourseProgressOrm,
    LessonProgressOrm,
    ModuleProgressOrm,
)

from ..mappers import LessonProgressMapper


class SqlLessonProgressRepository(SqlAlchemyRepository[LessonProgress, LessonProgressOrm]):
    model = LessonProgressOrm
    data_mapper = LessonProgressMapper

    def _by_member(self, member_id: UUID, resource_id: UUID) -> Select[tuple[LessonProgressOrm]]:
        return (
            select(self.model)
            .join(self.model.module_progress)
            .join(ModuleProgressOrm.course_progress)
            .join(MemberOrm, MemberOrm.id == CourseProgressOrm.member_id)
            .join(LessonOrm, LessonOrm.id == self.model.lesson_id)
            .join(ModuleOrm, ModuleOrm.id == LessonOrm.module_id)
            .where(
                CourseProgressOrm.member_id == member_id,
                CourseProgressOrm.course_id == MemberOrm.course_id,
                MemberOrm.deleted_at.is_(None),
                MemberOrm.role == MemberRole.MEMBER.value,
                MemberOrm.course_version_id == ModuleOrm.course_version_id,
                ModuleProgressOrm.module_id == ModuleOrm.id,
                self.model.lesson_id == resource_id,
                self.model.deleted_at.is_(None),
                ModuleProgressOrm.deleted_at.is_(None),
                CourseProgressOrm.deleted_at.is_(None),
                LessonOrm.deleted_at.is_(None),
                ModuleOrm.deleted_at.is_(None),
            )
        )

    async def read_with_lesson_and_member(
        self,
        lesson_id: UUID,
        member_id: UUID,
    ) -> LessonProgress | None:
        stmt = self._by_member(member_id, lesson_id)
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        return None if model is None else self.data_mapper.from_model(model)

    async def get_by_member(self, member_id: UUID, resource_id: UUID) -> LessonProgress | None:
        model = await self._session.scalar(self._by_member(member_id, resource_id))
        return None if model is None else self.data_mapper.from_model(model)

    async def exist_by_member(self, member_id: UUID, resource_id: UUID) -> bool:
        stmt = select(
            select(1)
            .select_from(LessonProgressOrm)
            .join(ModuleProgressOrm, ModuleProgressOrm.id == LessonProgressOrm.module_progress_id)
            .join(CourseProgressOrm, CourseProgressOrm.id == ModuleProgressOrm.course_progress_id)
            .join(MemberOrm, MemberOrm.id == CourseProgressOrm.member_id)
            .join(LessonOrm, LessonOrm.id == LessonProgressOrm.lesson_id)
            .join(ModuleOrm, ModuleOrm.id == LessonOrm.module_id)
            .where(
                CourseProgressOrm.member_id == member_id,
                MemberOrm.course_id == CourseProgressOrm.course_id,
                MemberOrm.course_version_id == ModuleOrm.course_version_id,
                ModuleProgressOrm.module_id == ModuleOrm.id,
                LessonProgressOrm.lesson_id == resource_id,
            )
            .exists()
        )
        return bool(await self._session.scalar(stmt))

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
