from typing import Any

from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page, Sort, create_page
from ddf.infra.database.sqlalchemy import SqlAlchemyRepository
from ddf.infra.database.sqlalchemy.utils import paginate
from sqlalchemy import ColumnElement, String, and_, case, func, literal, or_, select
from sqlalchemy.dialects.postgresql import JSONB, array

from src.courses.application.catalog.dtos.basic import (
    BasicInfoDTO,
    CourseBasicInfoDTO,
    StudentLearningProgramDTO,
)
from src.courses.application.catalog.dtos.course import CourseListResponse, PublicCourseFilters
from src.courses.application.catalog.dtos.settings import AssignmentSettingsDTO, CourseSettingsDTO
from src.courses.domain.assessment.enums import AssignmentStatus, AssignmentType
from src.courses.domain.catalog.entities import Course
from src.courses.domain.catalog.enums import CourseVersionStatus, CourseVisibility
from src.courses.infra.assessment.database.models import AssignmentOrm, AssignmentVersionOrm
from src.courses.infra.enrollment.database.models import MemberOrm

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
            .execution_options(populate_existing=True)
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
        self, pagination: OffsetPagination, filters: PublicCourseFilters | None = None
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
        if filters is not None and filters.search:
            search = f"%{filters.search.strip()}%"
            stmt = stmt.where(
                or_(
                    CourseVersionOrm.title.ilike(search),
                    CourseVersionOrm.description.ilike(search),
                    CourseVersionOrm.tags.cast(String).ilike(search),
                    CourseVersionOrm.difficulty.ilike(search),
                )
            )
        if filters is not None and filters.tags:
            stmt = stmt.where(CourseVersionOrm.tags.contains(filters.tags))
        if filters is not None and filters.difficulty is not None:
            stmt = stmt.where(CourseVersionOrm.difficulty == filters.difficulty.value)
        field, direction = "created_at", "desc"
        if filters is not None and filters.sort:
            field, separator, direction = filters.sort.partition(":")
            if not separator:
                field, direction = (
                    filters.sort.lstrip("-"),
                    "asc" if filters.sort.startswith("-") else "desc",
                )
        if field not in {"created_at", "popularity", "title", "difficulty"}:
            raise ValueError(f"Unsupported course sort field: {field}")
        if direction not in {"asc", "desc"}:
            raise ValueError(f"Unsupported course sort direction: {direction}")
        sort_column = {
            "created_at": CourseOrm.created_at,
            "popularity": CourseOrm.popularity,
            "title": CourseVersionOrm.title,
            "difficulty": CourseVersionOrm.difficulty,
        }[field]
        stmt = stmt.order_by(
            sort_column.asc() if direction == "asc" else sort_column.desc(),
            CourseOrm.id.asc(),
        )
        total = (
            await self._session.scalar(
                select(func.count()).select_from(stmt.order_by(None).subquery())
            )
            or 0
        )
        stmt = stmt.offset(pagination.offset).limit(pagination.size)
        models = list((await self._session.scalars(stmt)).all())
        return create_page(
            pagination,
            [self.data_mapper.from_model(model) for model in models],
            total=total,
        )

    async def find_user_courses(
        self, user_id: UUID, pagination: OffsetPagination, *, organization_id: UUID
    ) -> Page[CourseListResponse]:
        working = CourseVersionOrm.__table__.alias("working_version")
        published = CourseVersionOrm.__table__.alias("published_version")
        stmt = (
            select(
                CourseOrm.id,
                CourseOrm.created_at,
                CourseOrm.updated_at,
                CourseOrm.popularity,
                CourseOrm.creator_id,
                CourseOrm.organization_id,
                CourseOrm.visibility,
                CourseOrm.enrollment_mode,
                CourseOrm.archived_at,
                CourseOrm.published_version_id,
                func.coalesce(working.c.id, published.c.id).label("version_id"),
                case((working.c.id.is_not(None), working.c.title), else_=published.c.title).label(
                    "title"
                ),
                case(
                    (working.c.id.is_not(None), working.c.description),
                    else_=published.c.description,
                ).label("description"),
                case(
                    (working.c.id.is_not(None), working.c.difficulty), else_=published.c.difficulty
                ).label("difficulty"),
                func.coalesce(
                    case((working.c.id.is_not(None), working.c.tags), else_=published.c.tags),
                    literal([], type_=JSONB),
                ).label("tags"),
                case(
                    (working.c.id.is_not(None), working.c.image_url), else_=published.c.image_url
                ).label("image_url"),
                func.coalesce(
                    case(
                        (working.c.id.is_not(None), working.c.learning_objectives),
                        else_=published.c.learning_objectives,
                    ),
                    literal([], type_=JSONB),
                ).label("learning_objectives"),
                case(
                    (working.c.id.is_not(None), working.c.version), else_=published.c.version
                ).label("version"),
                case(
                    (working.c.id.is_not(None), working.c.status), else_=published.c.status
                ).label("version_status"),
                published.c.version.label("published_version"),
            )
            .select_from(CourseOrm)
            .outerjoin(
                working,
                and_(
                    working.c.course_id == CourseOrm.id,
                    working.c.deleted_at.is_(None),
                    working.c.status.in_(["draft", "in_generation"]),
                ),
            )
            .outerjoin(
                published,
                and_(
                    published.c.id == CourseOrm.published_version_id,
                    published.c.course_id == CourseOrm.id,
                    published.c.deleted_at.is_(None),
                    published.c.status == "published",
                ),
            )
            .where(
                CourseOrm.creator_id == user_id,
                CourseOrm.organization_id == organization_id,
                CourseOrm.deleted_at.is_(None),
            )
        )
        return await self._course_list_page(stmt, pagination)

    async def find_member_courses(
        self, user_id: UUID, pagination: OffsetPagination, *, organization_id: UUID
    ) -> Page[CourseListResponse]:
        published = CourseVersionOrm.__table__.alias("student_published_version")
        stmt = (
            select(
                CourseOrm.id,
                CourseOrm.created_at,
                CourseOrm.updated_at,
                CourseOrm.popularity,
                CourseOrm.creator_id,
                CourseOrm.organization_id,
                CourseOrm.visibility,
                CourseOrm.enrollment_mode,
                CourseOrm.archived_at,
                CourseOrm.published_version_id,
                CourseVersionOrm.id.label("version_id"),
                CourseVersionOrm.title,
                CourseVersionOrm.description,
                CourseVersionOrm.difficulty,
                CourseVersionOrm.tags,
                CourseVersionOrm.image_url,
                CourseVersionOrm.learning_objectives,
                CourseVersionOrm.version,
                CourseVersionOrm.status.label("version_status"),
                published.c.version.label("published_version"),
            )
            .select_from(CourseOrm)
            .join(
                MemberOrm,
                and_(
                    MemberOrm.course_id == CourseOrm.id,
                    MemberOrm.user_id == user_id,
                    MemberOrm.role == "student",
                    MemberOrm.deleted_at.is_(None),
                ),
            )
            .join(
                CourseVersionOrm,
                and_(
                    CourseVersionOrm.id == MemberOrm.course_version_id,
                    CourseVersionOrm.course_id == CourseOrm.id,
                    CourseVersionOrm.deleted_at.is_(None),
                    CourseVersionOrm.status.in_(["published", "archived"]),
                ),
            )
            .outerjoin(
                published,
                and_(
                    published.c.id == CourseOrm.published_version_id,
                    published.c.course_id == CourseOrm.id,
                    published.c.deleted_at.is_(None),
                    published.c.status == "published",
                ),
            )
            .where(CourseOrm.organization_id == organization_id, CourseOrm.deleted_at.is_(None))
        )
        return await self._course_list_page(stmt, pagination)

    async def _course_list_page(
        self, stmt, pagination: OffsetPagination
    ) -> Page[CourseListResponse]:
        total = (
            await self._session.scalar(
                select(func.count()).select_from(stmt.order_by(None).subquery())
            )
            or 0
        )
        rows = (
            (
                await self._session.execute(
                    stmt.order_by(CourseOrm.created_at.desc(), CourseOrm.id.asc())
                    .offset(pagination.offset)
                    .limit(pagination.size)
                )
            )
            .mappings()
            .all()
        )
        return create_page(
            pagination, [CourseListResponse.model_validate(row) for row in rows], total=total
        )

    async def read_public_version_metadata(
        self, version_ids: list[UUID]
    ) -> dict[UUID, dict[str, object]]:
        if not version_ids:
            return {}
        stmt = select(
            CourseVersionOrm.id,
            CourseVersionOrm.title,
            CourseVersionOrm.description,
            CourseVersionOrm.difficulty,
            CourseVersionOrm.tags,
            CourseVersionOrm.image_url,
            CourseVersionOrm.learning_objectives,
            CourseVersionOrm.version,
        ).where(
            CourseVersionOrm.id.in_(version_ids),
            CourseVersionOrm.deleted_at.is_(None),
        )
        rows = (await self._session.execute(stmt)).all()
        return {
            row.id: {
                "title": row.title,
                "description": row.description,
                "difficulty": row.difficulty,
                "tags": row.tags,
                "image_url": row.image_url,
                "learning_objectives": row.learning_objectives,
                "version": row.version,
            }
            for row in rows
        }

    async def select_modules_by_version_id(self, version_id: UUID) -> list[BasicInfoDTO]:
        stmt = (
            select(ModuleOrm.id, ModuleOrm.title, ModuleOrm.rank)
            .join(CourseVersionOrm, CourseVersionOrm.id == ModuleOrm.course_version_id)
            .where(
                CourseVersionOrm.id == version_id,
                CourseVersionOrm.deleted_at.is_(None),
                ModuleOrm.deleted_at.is_(None),
            )
            .order_by(ModuleOrm.rank, ModuleOrm.id)
        )
        rows = (await self._session.execute(stmt)).all()
        return [BasicInfoDTO(id=row.id, title=row.title, rank=row.rank) for row in rows]

    @staticmethod
    def _assignment_types() -> ColumnElement[list[str]]:
        practice_enabled = func.coalesce(
            CourseVersionOrm.assignment_settings["practice_enabled"].as_boolean(), True
        )
        tests_enabled = func.coalesce(
            CourseVersionOrm.assignment_settings["tests_enabled"].as_boolean(), True
        )
        enabled_assignment_type = or_(
            and_(AssignmentOrm.type == AssignmentType.PRACTICE.value, practice_enabled),
            and_(AssignmentOrm.type == AssignmentType.TEST.value, tests_enabled),
        )
        latest_version = (
            select(func.max(AssignmentVersionOrm.version))
            .where(
                AssignmentVersionOrm.assignment_id == AssignmentOrm.id,
                AssignmentVersionOrm.deleted_at.is_(None),
            )
            .correlate(AssignmentOrm)
            .scalar_subquery()
        )
        return (
            select(
                func.coalesce(
                    func.array_agg(AssignmentOrm.type.distinct()), array([], type_=String)
                )
            )
            .select_from(AssignmentOrm)
            .join(
                AssignmentVersionOrm,
                (AssignmentVersionOrm.assignment_id == AssignmentOrm.id)
                & (AssignmentVersionOrm.version == latest_version),
            )
            .where(
                AssignmentOrm.unit_type == "course",
                AssignmentOrm.unit_id == CourseOrm.id,
                AssignmentOrm.course_version_id == CourseVersionOrm.id,
                AssignmentOrm.status == AssignmentStatus.PUBLISHED.value,
                AssignmentOrm.deleted_at.is_(None),
                AssignmentVersionOrm.deleted_at.is_(None),
                enabled_assignment_type,
            )
            .correlate(CourseOrm, CourseVersionOrm)
            .scalar_subquery()
            .label("assignment_types")
        )

    async def get_student_learning_program(
        self,
        *,
        member_id: UUID,
        user_id: UUID,
        course_id: UUID,
        course_version_id: UUID,
    ) -> StudentLearningProgramDTO | None:
        stmt = (
            select(
                CourseVersionOrm.course_id,
                CourseVersionOrm.id.label("course_version_id"),
                CourseVersionOrm.title,
                CourseVersionOrm.description,
                CourseVersionOrm.difficulty,
                CourseVersionOrm.tags,
                CourseVersionOrm.image_url,
                CourseVersionOrm.learning_objectives,
                CourseVersionOrm.version,
                CourseVersionOrm.course_settings,
                CourseVersionOrm.assignment_settings,
                self._assignment_types(),
            )
            .select_from(MemberOrm)
            .join(CourseOrm, CourseOrm.id == MemberOrm.course_id)
            .join(
                CourseVersionOrm,
                (CourseVersionOrm.id == MemberOrm.course_version_id)
                & (CourseVersionOrm.course_id == MemberOrm.course_id),
            )
            .where(
                MemberOrm.id == member_id,
                MemberOrm.user_id == user_id,
                MemberOrm.course_id == course_id,
                MemberOrm.course_version_id == course_version_id,
                MemberOrm.role == "student",
                MemberOrm.deleted_at.is_(None),
                CourseOrm.deleted_at.is_(None),
                CourseVersionOrm.deleted_at.is_(None),
                CourseVersionOrm.status.in_(
                    (CourseVersionStatus.PUBLISHED.value, CourseVersionStatus.ARCHIVED.value)
                ),
            )
        )
        row = (await self._session.execute(stmt)).one_or_none()
        if row is None:
            return None
        return StudentLearningProgramDTO(
            id=row.course_id,
            version_id=row.course_version_id,
            title=row.title,
            description=row.description,
            difficulty=row.difficulty,
            tags=row.tags,
            image_url=row.image_url,
            learning_objectives=row.learning_objectives,
            version=row.version,
            modules=[],
            course_settings=CourseSettingsDTO.model_validate(row.course_settings),
            assignment_settings=AssignmentSettingsDTO.model_validate(row.assignment_settings),
            assignment_types=row.assignment_types,
        )

    async def get_by_id_basic_info(self, uid: UUID) -> CourseBasicInfoDTO | None:
        stmt = (
            select(
                CourseVersionOrm.course_id,
                CourseVersionOrm.id.label("course_version_id"),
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
        modules = await self.select_modules_by_version_id(row.course_version_id)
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
