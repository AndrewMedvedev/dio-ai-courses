from typing import Any

from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page, Sort
from ddf.infra.database.sqlalchemy import SqlAlchemyRepository
from ddf.infra.database.sqlalchemy.utils import paginate
from sqlalchemy import ColumnElement, String, func, select
from sqlalchemy.dialects.postgresql import array

from src.courses.application.catalog.dtos.basic import BasicInfoDTO, CourseBasicInfoDTO
from src.courses.application.catalog.dtos.settings import AssignmentSettingsDTO, CourseSettingsDTO
from src.courses.domain.assessment.enums import AssignmentStatus
from src.courses.domain.catalog.entities import Course
from src.courses.domain.catalog.enums import CourseVersionStatus, CourseVisibility
from src.courses.infra.assessment.database.models import AssignmentOrm, AssignmentVersionOrm
from src.courses.infra.enrollment.database.models import MemberOrm
from src.shared.application.dtos import BaseQueryParamFilters

from ..mappers import CourseMapper, CourseVersionMapper
from ..models import CourseOrm, CourseVersionOrm, ModuleOrm


class SqlCourseRepository(SqlAlchemyRepository[Course, CourseOrm]):
    model = CourseOrm
    data_mapper = CourseMapper

    async def lock_for_update(self, course_id: UUID) -> Course | None:
        stmt = (
            select(self.model)
            .where(
                self.model.id == course_id,
                self.model.deleted_at.is_(None),
            )
            .with_for_update()
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return self.data_mapper.from_model(model) if model is not None else None

    async def read_course_settings(self, course_id: UUID) -> CourseSettingsDTO | None:
        settings = await self._published_settings(course_id, CourseVersionOrm.course_settings)
        return CourseSettingsDTO.model_validate(settings) if settings is not None else None

    async def read_assignment_settings(self, course_id: UUID) -> AssignmentSettingsDTO | None:
        settings = await self._published_settings(course_id, CourseVersionOrm.assignment_settings)
        return AssignmentSettingsDTO.model_validate(settings) if settings is not None else None

    async def read_course_settings_for_version(self, version_id: UUID) -> CourseSettingsDTO | None:
        value = await self._session.scalar(
            select(CourseVersionOrm.course_settings).where(
                CourseVersionOrm.id == version_id, CourseVersionOrm.deleted_at.is_(None)
            )
        )
        return CourseSettingsDTO.model_validate(value) if value is not None else None

    async def read_assignment_settings_for_version(
        self, version_id: UUID
    ) -> AssignmentSettingsDTO | None:
        value = await self._session.scalar(
            select(CourseVersionOrm.assignment_settings).where(
                CourseVersionOrm.id == version_id, CourseVersionOrm.deleted_at.is_(None)
            )
        )
        return AssignmentSettingsDTO.model_validate(value) if value is not None else None

    async def _published_settings(self, course_id: UUID, column):
        stmt = (
            select(column)
            .select_from(CourseOrm)
            .join(
                CourseVersionOrm,
                (CourseVersionOrm.id == CourseOrm.published_version_id)
                & (CourseVersionOrm.course_id == CourseOrm.id),
            )
            .where(CourseOrm.id == course_id, CourseOrm.deleted_at.is_(None))
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def find(
        self, pagination: OffsetPagination, filters: BaseQueryParamFilters | None = None
    ) -> Page[Course]:
        stmt = (
            select(CourseOrm)
            .join(
                CourseVersionOrm,
                (CourseVersionOrm.id == CourseOrm.published_version_id)
                & (CourseVersionOrm.course_id == CourseOrm.id),
            )
            .where(
                CourseOrm.deleted_at.is_(None),
                CourseOrm.archived_at.is_(None),
                CourseOrm.visibility == CourseVisibility.PUBLIC.value,
                CourseVersionOrm.deleted_at.is_(None),
                CourseVersionOrm.status == CourseVersionStatus.PUBLISHED.value,
            )
        )
        sort = Sort(field="created_at", direction="desc")
        if filters is not None and filters.sort:
            sort = Sort(field="created_at", direction="desc")
        return await paginate(
            session=self._session,
            model=CourseOrm,
            stmt=stmt,
            pagination=pagination,
            from_model=self.data_mapper.from_model,
            sort=sort,
        )

    async def find_user_courses(
        self, user_id: UUID, pagination: OffsetPagination, *, organization_id: UUID
    ) -> Page[Course]:
        stmt = select(CourseOrm).where(
            CourseOrm.creator_id == user_id,
            CourseOrm.organization_id == organization_id,
            CourseOrm.deleted_at.is_(None),
        )
        return await paginate(
            session=self._session,
            model=CourseOrm,
            stmt=stmt,
            pagination=pagination,
            from_model=self.data_mapper.from_model,
            sort=Sort(field="created_at", direction="desc"),
        )

    async def find_member_courses(
        self, user_id: UUID, pagination: OffsetPagination, *, organization_id: UUID
    ) -> Page[Course]:
        stmt = (
            select(CourseOrm)
            .join(MemberOrm, MemberOrm.course_id == CourseOrm.id)
            .where(
                MemberOrm.user_id == user_id,
                MemberOrm.deleted_at.is_(None),
                CourseOrm.organization_id == organization_id,
                CourseOrm.deleted_at.is_(None),
            )
            .distinct()
        )
        return await paginate(
            session=self._session,
            model=CourseOrm,
            stmt=stmt,
            pagination=pagination,
            from_model=self.data_mapper.from_model,
            sort=Sort(field="created_at", direction="desc"),
        )

    async def select_modules_by_id_course(self, course_id: UUID) -> list[BasicInfoDTO]:
        stmt = (
            select(ModuleOrm.id, ModuleOrm.title, ModuleOrm.rank)
            .join(CourseVersionOrm, CourseVersionOrm.id == ModuleOrm.course_version_id)
            .join(
                CourseOrm,
                (CourseOrm.id == CourseVersionOrm.course_id)
                & (CourseOrm.published_version_id == CourseVersionOrm.id),
            )
            .where(
                CourseOrm.id == course_id,
                ModuleOrm.deleted_at.is_(None),
                CourseVersionOrm.deleted_at.is_(None),
            )
            .order_by(ModuleOrm.rank, ModuleOrm.id)
        )
        rows = (await self._session.execute(stmt)).all()
        return [BasicInfoDTO(id=row.id, title=row.title, rank=row.rank) for row in rows]

    @staticmethod
    def _assignment_types() -> ColumnElement[list[str]]:
        latest_version = (
            select(func.max(AssignmentVersionOrm.version))
            .where(
                AssignmentVersionOrm.assignment_id == AssignmentOrm.id,
                AssignmentVersionOrm.deleted_at.is_(None),
            )
            .scalar_subquery()
        )
        return (
            select(
                func.coalesce(
                    func.array_agg(AssignmentOrm.type.distinct()), array([], type_=String)
                )
            )
            .select_from(AssignmentOrm)
            .join(CourseVersionOrm, CourseVersionOrm.id == AssignmentOrm.course_version_id)
            .join(
                CourseOrm,
                (CourseOrm.id == CourseVersionOrm.course_id)
                & (CourseOrm.published_version_id == CourseVersionOrm.id),
            )
            .join(
                AssignmentVersionOrm,
                (AssignmentVersionOrm.assignment_id == AssignmentOrm.id)
                & (AssignmentVersionOrm.version == latest_version),
            )
            .where(
                AssignmentOrm.unit_type == "course",
                AssignmentOrm.unit_id == CourseOrm.id,
                AssignmentOrm.status == AssignmentStatus.PUBLISHED.value,
                AssignmentOrm.deleted_at.is_(None),
                AssignmentVersionOrm.deleted_at.is_(None),
            )
            .correlate(CourseOrm)
            .scalar_subquery()
            .label("assignment_types")
        )

    async def get_by_id_basic_info(self, uid: UUID) -> CourseBasicInfoDTO | None:
        stmt = (
            select(
                CourseVersionOrm.course_id,
                CourseVersionOrm.title,
                CourseVersionOrm.description,
                CourseVersionOrm.difficulty,
                CourseVersionOrm.tags,
                CourseVersionOrm.learning_objectives,
                CourseVersionOrm.version,
                CourseVersionOrm.course_settings,
                CourseVersionOrm.assignment_settings,
                self._assignment_types(),
            )
            .select_from(CourseOrm)
            .join(
                CourseVersionOrm,
                (CourseVersionOrm.id == CourseOrm.published_version_id)
                & (CourseVersionOrm.course_id == CourseOrm.id),
            )
            .where(
                CourseOrm.id == uid,
                CourseOrm.deleted_at.is_(None),
                CourseOrm.archived_at.is_(None),
                CourseVersionOrm.status == CourseVersionStatus.PUBLISHED.value,
                CourseVersionOrm.deleted_at.is_(None),
                CourseOrm.visibility != CourseVisibility.PRIVATE.value,
            )
        )
        row = (await self._session.execute(stmt)).one_or_none()
        if row is None:
            return None
        modules = await self.select_modules_by_id_course(uid)
        return CourseVersionMapper.basic_info_mapper(row, modules)

    async def read_course_version(self, uid: UUID) -> int | None:
        stmt = (
            select(CourseVersionOrm.version)
            .select_from(CourseOrm)
            .join(
                CourseVersionOrm,
                (CourseVersionOrm.id == CourseOrm.published_version_id)
                & (CourseVersionOrm.course_id == CourseOrm.id),
            )
            .where(CourseOrm.id == uid, CourseVersionOrm.deleted_at.is_(None))
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def read_course_organization_id(self, uid: UUID) -> UUID | None:
        stmt = select(CourseOrm.organization_id).where(
            CourseOrm.id == uid,
            CourseOrm.deleted_at.is_(None),
        )
        return await self._session.scalar(stmt)

    async def read_course_ownership(self, uid: UUID) -> tuple[UUID, UUID, UUID | None] | None:
        course = await self._session.get(CourseOrm, uid)
        if course is None or course.deleted_at is not None:
            return None
        return uid, course.creator_id, course.published_version_id

    async def find_members(self, course_id: UUID, pagination: OffsetPagination) -> Page[Course]:
        stmt = select(CourseOrm).where(CourseOrm.id == course_id)
        return await paginate(
            session=self._session,
            model=CourseOrm,
            stmt=stmt,
            pagination=pagination,
            from_model=self.data_mapper.from_model,
            sort=Sort(field="created_at", direction="desc"),
        )

    async def read_assignment_context(self, uid: UUID) -> dict[str, Any] | None:
        course = (
            (
                await self._session.execute(
                    select(
                        CourseVersionOrm.title,
                        CourseVersionOrm.description,
                        CourseVersionOrm.difficulty,
                        CourseVersionOrm.tags,
                        CourseVersionOrm.learning_objectives,
                    )
                    .select_from(CourseOrm)
                    .join(CourseVersionOrm, CourseVersionOrm.id == CourseOrm.published_version_id)
                    .where(CourseOrm.id == uid, CourseVersionOrm.deleted_at.is_(None))
                )
            )
            .mappings()
            .one_or_none()
        )
        if course is None:
            return None
        modules = (
            await self._session.execute(
                select(ModuleOrm.title, ModuleOrm.description, ModuleOrm.learning_objectives)
                .select_from(ModuleOrm)
                .join(CourseVersionOrm, CourseVersionOrm.id == ModuleOrm.course_version_id)
                .join(CourseOrm, CourseOrm.id == CourseVersionOrm.course_id)
                .where(
                    CourseVersionOrm.id == CourseOrm.published_version_id,
                    CourseOrm.id == uid,
                    ModuleOrm.deleted_at.is_(None),
                )
                .order_by(ModuleOrm.rank, ModuleOrm.id)
            )
        ).mappings()
        return {"course": dict(course), "modules": [dict(module) for module in modules]}
