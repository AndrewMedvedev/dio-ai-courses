from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page, Sort, create_page
from ddf.infra.database.sqlalchemy import SqlAlchemyRepository
from ddf.infra.database.sqlalchemy.utils import paginate
from sqlalchemy import Select, String, func, or_, select, true
from sqlalchemy.orm import aliased

from src.courses.application.catalog.dtos.course import (
    CourseListResponse,
    PublicCourseFilters,
    PublicCourseResponse,
)
from src.courses.domain.catalog.entities import Course
from src.courses.domain.catalog.enums import CourseVersionStatus, CourseVisibility

from ..mappers import CourseMapper
from ..models import CourseOrm, CourseVersionOrm


class SqlCourseRepository(SqlAlchemyRepository[Course, CourseOrm]):
    model = CourseOrm
    data_mapper = CourseMapper

    @staticmethod
    def _public_courses():
        return (
            select(CourseOrm)
            .join(
                CourseVersionOrm,
                (CourseVersionOrm.id == CourseOrm.published_version_id)
                & (CourseVersionOrm.course_id == CourseOrm.id),
            )
            .where(
                CourseOrm.deleted_at.is_(None),
                CourseOrm.visibility == CourseVisibility.PUBLIC.value,
                CourseVersionOrm.deleted_at.is_(None),
                CourseVersionOrm.status == CourseVersionStatus.PUBLISHED.value,
            )
        )

    @staticmethod
    def _version_fields(version):
        return (
            version.title,
            version.description,
            version.difficulty,
            version.tags,
            version.image_id,
            version.learning_objectives,
            version.version,
        )

    async def _list_page[ResponseT: PublicCourseResponse](
        self, stmt: Select, pagination: OffsetPagination, response: type[ResponseT]
    ) -> Page[ResponseT]:
        total = await self._session.scalar(
            select(func.count()).select_from(stmt.order_by(None).subquery())
        )
        rows = await self._session.execute(stmt.offset(pagination.offset).limit(pagination.size))
        return create_page(
            pagination, [response.model_validate(row) for row in rows.mappings()], total=total or 0
        )

    async def find_public_courses(
        self, pagination: OffsetPagination, filters: PublicCourseFilters | None = None
    ) -> Page[PublicCourseResponse]:
        stmt = self._public_courses().with_only_columns(
            *self.model.__table__.columns, *self._version_fields(CourseVersionOrm)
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

        field, direction = "created_at", "desc"
        if filters and filters.sort:
            field, separator, direction = filters.sort.partition(":")
            if not separator:
                field = filters.sort.lstrip("-")
                direction = "asc" if filters.sort.startswith("-") else "desc"
        columns = {
            "created_at": self.model.created_at,
            "popularity": self.model.popularity,
            "title": CourseVersionOrm.title,
            "difficulty": CourseVersionOrm.difficulty,
        }
        if field not in columns or direction not in {"asc", "desc"}:
            raise ValueError(f"Unsupported course sort: {field}:{direction}")
        column = columns[field]
        stmt = stmt.order_by(
            column.asc() if direction == "asc" else column.desc(), CourseOrm.id.asc()
        )
        return await self._list_page(stmt, pagination, PublicCourseResponse)

    async def find_user_courses(
        self, user_id: UUID, pagination: OffsetPagination, *, organization_id: UUID
    ) -> Page[CourseListResponse]:
        working = CourseVersionOrm.status.in_(("draft", "in_generation"))
        selected = (
            select(CourseVersionOrm)
            .where(
                CourseVersionOrm.course_id == CourseOrm.id,
                CourseVersionOrm.deleted_at.is_(None),
                or_(
                    working,
                    (
                        (CourseVersionOrm.id == self.model.published_version_id)
                        & (CourseVersionOrm.status == CourseVersionStatus.PUBLISHED.value)
                    ),
                ),
            )
            .order_by(working.desc(), CourseVersionOrm.version.desc())
            .limit(1)
            .correlate(self.model)
            .lateral("selected_version")
        )
        version = aliased(CourseVersionOrm, selected)
        published = aliased(CourseVersionOrm)
        stmt = (
            select(
                *self.model.__table__.columns,
                *self._version_fields(version),
                version.id.label("version_id"),
                version.status.label("version_status"),
                published.version.label("published_version"),
            )
            .select_from(self.model)
            .join(selected, true())
            .outerjoin(
                published,
                (
                    (published.id == self.model.published_version_id)
                    & (published.course_id == self.model.id)
                    & published.deleted_at.is_(None)
                    & (published.status == CourseVersionStatus.PUBLISHED.value)
                ),
            )
            .where(
                self.model.creator_id == user_id,
                self.model.organization_id == organization_id,
                self.model.deleted_at.is_(None),
            )
            .order_by(self.model.created_at.desc(), self.model.id.desc())
        )
        return await self._list_page(stmt, pagination, CourseListResponse)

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
