from uuid import UUID

from ddf.infra.database.sqlalchemy import SqlAlchemyRepository
from sqlalchemy import exists, select

from src.courses.domain.enrollment.vo import MemberRole
from src.courses.domain.learning.entities import ModuleProgress
from src.courses.infra.catalog.database.models import CourseOrm, ModuleOrm
from src.courses.infra.enrollment.database.models import MemberOrm

from ..mappers import ModuleProgressMapper
from ..models import CourseProgressOrm, ModuleProgressOrm


class SqlModuleProgressRepository(SqlAlchemyRepository[ModuleProgress, ModuleProgressOrm]):
    model = ModuleProgressOrm
    data_mapper = ModuleProgressMapper

    async def get_by_member(self, member_id: UUID, resource_id: UUID) -> ModuleProgress | None:
        stmt = (
            select(self.model)
            .join(self.model.course_progress)
            .join(MemberOrm, MemberOrm.id == CourseProgressOrm.member_id)
            .join(ModuleOrm, ModuleOrm.id == self.model.module_id)
            .where(
                CourseProgressOrm.member_id == member_id,
                CourseProgressOrm.course_id == MemberOrm.course_id,
                MemberOrm.course_version_id == ModuleOrm.course_version_id,
                self.model.module_id == resource_id,
                CourseProgressOrm.deleted_at.is_(None),
                MemberOrm.deleted_at.is_(None),
                MemberOrm.role == MemberRole.MEMBER.value,
                ModuleOrm.deleted_at.is_(None),
                self.model.deleted_at.is_(None),
            )
        )
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        return None if model is None else self.data_mapper.from_model(model)

    async def exist_by_member(self, member_id: UUID, resource_id: UUID) -> bool:
        stmt = select(
            exists(
                select(1)
                .select_from(self.model)
                .join(CourseProgressOrm, CourseProgressOrm.id == self.model.course_progress_id)
                .join(MemberOrm, MemberOrm.id == CourseProgressOrm.member_id)
                .join(ModuleOrm, ModuleOrm.id == self.model.module_id)
                .where(
                    MemberOrm.id == member_id,
                    MemberOrm.course_id == CourseProgressOrm.course_id,
                    MemberOrm.course_version_id == ModuleOrm.course_version_id,
                    self.model.module_id == resource_id,
                )
            )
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
            .join(CourseProgressOrm, CourseProgressOrm.id == self.model.course_progress_id)
            .join(CourseOrm, CourseOrm.id == CourseProgressOrm.course_id)
            .where(self.model.id == uid)
        )

        row = (await self._session.execute(stmt)).one_or_none()

        return (row.course_id, row.creator_id) if row is not None else None
