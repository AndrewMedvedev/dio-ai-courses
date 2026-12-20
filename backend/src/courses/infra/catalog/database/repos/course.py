from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page, create_page
from ddf.infra.database.sqlalchemy import SqlAlchemyRepository
from sqlalchemy import Select, String, func, or_, select
from sqlalchemy.orm import aliased
from sqlalchemy.sql import exists

from src.courses.application.catalog.dtos.basic import CourseVersionBasicInfoDTO
from src.courses.application.catalog.dtos.course import PublicCourseFilters
from src.courses.application.catalog.dtos.settings import CourseSettingsDTO
from src.courses.domain.catalog.entities import Course
from src.courses.domain.catalog.enums import CourseVersionStatus, CourseVisibility
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.infra.enrollment.database.models import MemberOrm

from ..mappers import CourseMapper, CourseVersionMapper
from ..models import CourseOrm, CourseVersionOrm
from .version import SqlCourseVersionRepository


class SqlCourseRepository(SqlAlchemyRepository[Course, CourseOrm]):
    model = CourseOrm
    data_mapper = CourseMapper

    async def exists(self, uid: UUID) -> bool:
        stmt = select(exists().where(self.model.id == uid))
        return bool(await self._session.scalar(stmt))

    async def _paginate_versions(
        self, stmt: Select, pagination: OffsetPagination
    ) -> Page[CourseVersionBasicInfoDTO]:
        ids = stmt.with_only_columns(CourseVersionOrm.id).order_by(None).subquery()
        total = await self._session.scalar(select(func.count()).select_from(ids))
        rows = await self._session.execute(stmt.offset(pagination.offset).limit(pagination.size))
        items = [CourseVersionMapper.basic_info_mapper(*row) for row in rows]
        return create_page(pagination, items, total=total or 0)

    async def find_public_courses(
        self, pagination: OffsetPagination, filters: PublicCourseFilters | None = None
    ) -> Page[CourseVersionBasicInfoDTO]:
        stmt = (
            SqlCourseVersionRepository.basic_info_query()
            .join(CourseOrm, CourseOrm.id == CourseVersionOrm.course_id)
            .where(
                CourseOrm.deleted_at.is_(None),
                CourseOrm.visibility == CourseVisibility.PUBLIC.value,
                CourseOrm.published_version_id == CourseVersionOrm.id,
                CourseVersionOrm.status == CourseVersionStatus.PUBLISHED.value,
            )
        )
        if filters and filters.search and filters.search.strip():
            search = filters.search.strip()
            stmt = stmt.where(
                or_(
                    CourseVersionOrm.title.icontains(search, autoescape=True),
                    CourseVersionOrm.description.icontains(search, autoescape=True),
                    CourseVersionOrm.tags.cast(String).icontains(search, autoescape=True),
                    CourseVersionOrm.difficulty.icontains(search, autoescape=True),
                )
            )
        if filters and filters.tags:
            stmt = stmt.where(CourseVersionOrm.tags.contains(filters.tags))
        if filters and filters.difficulty:
            stmt = stmt.where(CourseVersionOrm.difficulty == filters.difficulty.value)

        order = (filters or PublicCourseFilters()).ordering
        columns = {
            "created_at": self.model.created_at,
            "popularity": self.model.popularity,
            "title": CourseVersionOrm.title,
            "difficulty": CourseVersionOrm.difficulty,
        }
        column = columns[order.field]
        stmt = stmt.order_by(
            column.asc() if order.direction == "asc" else column.desc(), CourseOrm.id.asc()
        )
        return await self._paginate_versions(stmt, pagination)

    async def find_user_courses(
        self, user_id: UUID, pagination: OffsetPagination, *, organization_id: UUID
    ) -> Page[CourseVersionBasicInfoDTO]:
        version = aliased(CourseVersionOrm)
        working = version.status.in_(
            (CourseVersionStatus.DRAFT, CourseVersionStatus.IN_GENERATION)
        )
        selected_id = (
            select(version.id)
            .where(
                version.course_id == CourseOrm.id,
                version.deleted_at.is_(None),
                or_(
                    working,
                    (version.id == CourseOrm.published_version_id)
                    & (version.status == CourseVersionStatus.PUBLISHED),
                ),
            )
            .order_by(working.desc(), version.version.desc())
            .limit(1)
            .correlate(CourseOrm)
            .scalar_subquery()
        )
        stmt = (
            SqlCourseVersionRepository.basic_info_query()
            .join(CourseOrm, CourseOrm.id == CourseVersionOrm.course_id)
            .where(
                CourseOrm.creator_id == user_id,
                CourseOrm.organization_id == organization_id,
                CourseOrm.deleted_at.is_(None),
                CourseVersionOrm.id == selected_id,
            )
            .order_by(CourseOrm.created_at.desc(), CourseOrm.id.desc())
        )
        return await self._paginate_versions(stmt, pagination)

    @staticmethod
    def _member_programs(user_id: UUID):
        return (
            SqlCourseVersionRepository.basic_info_query()
            .join(CourseOrm, CourseOrm.id == CourseVersionOrm.course_id)
            .join(MemberOrm, MemberOrm.course_id == CourseOrm.id)
            .where(
                MemberOrm.user_id == user_id,
                MemberOrm.role == MemberRole.MEMBER,
                MemberOrm.deleted_at.is_(None),
                MemberOrm.course_version_id == CourseVersionOrm.id,
                CourseOrm.deleted_at.is_(None),
                CourseVersionOrm.status.in_(
                    (CourseVersionStatus.PUBLISHED, CourseVersionStatus.ARCHIVED)
                ),
            )
        )

    async def find_member_courses(
        self, user_id: UUID, pagination: OffsetPagination, *, organization_id: UUID
    ) -> Page[CourseVersionBasicInfoDTO]:
        stmt = (
            self._member_programs(user_id)
            .where(CourseOrm.organization_id == organization_id)
            .order_by(MemberOrm.created_at.desc(), MemberOrm.id.desc())
        )
        return await self._paginate_versions(stmt, pagination)

    async def get_member_learning_program(
        self, *, member_id: UUID, user_id: UUID, course_id: UUID, course_version_id: UUID
    ) -> CourseVersionBasicInfoDTO | None:
        stmt = self._member_programs(user_id).where(
            MemberOrm.id == member_id,
            CourseOrm.id == course_id,
            CourseVersionOrm.id == course_version_id,
        )
        row = (await self._session.execute(stmt)).one_or_none()
        return None if row is None else CourseVersionMapper.basic_info_mapper(*row)

    async def read_course_settings(self, course_id: UUID) -> CourseSettingsDTO | None:
        stmt = (
            select(CourseVersionOrm.course_settings)
            .join(CourseOrm, CourseOrm.id == CourseVersionOrm.course_id)
            .where(
                CourseOrm.id == course_id,
                CourseOrm.deleted_at.is_(None),
                CourseOrm.published_version_id == CourseVersionOrm.id,
                CourseVersionOrm.deleted_at.is_(None),
                CourseVersionOrm.status == CourseVersionStatus.PUBLISHED,
            )
        )
        settings = await self._session.scalar(stmt)
        return None if settings is None else CourseSettingsDTO.model_validate(settings)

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
        return uid, course.creator_id, None
