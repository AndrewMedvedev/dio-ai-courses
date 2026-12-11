from typing import Any

import logging
from uuid import UUID

from ddf.infra.database.sqlalchemy.repository import SqlAlchemyRepository
from sqlalchemy import ColumnElement, String, case, func, select
from sqlalchemy.dialects.postgresql import array

from src.courses.application.catalog.dtos.basic import (
    BasicInfoDTO,
    CourseBasicInfoDTO,
)
from src.courses.application.catalog.dtos.course import (
    AssignmentSettingsDTO,
    CourseSettingsDTO,
)
from src.courses.application.catalog.enums import CourseVisibility
from src.courses.domain.assessment.enums import AssignmentStatus, AssignmentType
from src.courses.domain.catalog.entities import (
    Course,
)
from src.courses.domain.catalog.enums import (
    CourseStatus,
)
from src.courses.infra.assessment.database.models import AssignmentOrm, AssignmentVersionOrm
from src.courses.infra.enrollment.database.models import MemberOrm
from src.shared.application.dtos import BaseQueryParamFilters, Page, Pagination
from src.shared.infra.database.repos.sqlalchemy import paginate

from ..mappers import (
    CourseMapper,
)
from ..models import CourseOrm, ModuleOrm

logger = logging.getLogger(__name__)


class SqlCourseRepository(SqlAlchemyRepository[Course, CourseOrm]):
    model = CourseOrm
    data_mapper = CourseMapper  # type: ignore

    async def read_course_settings(self, course_id: UUID) -> CourseSettingsDTO:
        stmt = select(self.model.course_settings).where(self.model.id == course_id)
        result = await self._session.execute(stmt)
        settings = result.scalar_one_or_none()
        return CourseSettingsDTO.model_validate(settings)

    async def read_assignment_settings(self, course_id: UUID) -> AssignmentSettingsDTO:
        stmt = select(self.model.assignment_settings).where(self.model.id == course_id)
        result = await self._session.execute(stmt)
        settings = result.scalar_one_or_none()
        return AssignmentSettingsDTO.model_validate(settings)

    async def find(
        self,
        pagination: Pagination,
        filters: BaseQueryParamFilters | None = None,
    ) -> Page[Course]:
        """Для расширения логики фильтрации можно переопределить в дочерних классах."""

        stmt = (
            select(self.model)
            .order_by(self.model.created_at.desc())
            .where(
                self.model.status == CourseStatus.PUBLISHED,
                self.model.deleted_at.is_(None),
                self.model.course_settings["visibility"].astext == CourseVisibility.PUBLIC.value,
            )
        )

        return await paginate(
            session=self._session,
            model=self.model,
            stmt=stmt,
            pagination=pagination,
            mapper=self.data_mapper.from_model,
            sort=filters.sort if filters else "created_at:desc",
        )

    async def find_user_courses(
        self,
        user_id: UUID,
        pagination: Pagination,
        *,
        organization_id: UUID,
    ) -> Page[Course]:

        stmt = (
            select(self.model)
            .order_by(self.model.created_at.desc())
            .where(
                self.model.creator_id == user_id,
                self.model.organization_id == organization_id,
                self.model.deleted_at.is_(None),
            )
        )

        return await paginate(
            session=self._session,
            model=self.model,
            stmt=stmt,
            pagination=pagination,
            mapper=self.data_mapper.from_model,
        )

    async def find_member_courses(
        self,
        user_id: UUID,
        pagination: Pagination,
        *,
        organization_id: UUID,
    ) -> Page[Course]:
        """Получает курсы, на которые записан студент."""

        stmt = (
            select(self.model)
            .join(
                MemberOrm,
                MemberOrm.course_id == self.model.id,
            )
            .where(
                MemberOrm.user_id == user_id,
                MemberOrm.deleted_at.is_(None),
                self.model.organization_id == organization_id,
                self.model.deleted_at.is_(None),
                self.model.status.notin_(
                    [
                        CourseStatus.ARCHIVED,
                        CourseStatus.DRAFT,
                    ]
                ),
            )
        )

        return await paginate(
            session=self._session,
            model=self.model,
            stmt=stmt,
            pagination=pagination,
            mapper=self.data_mapper.from_model,
            sort="created_at:desc",
        )

    async def select_modules_by_id_course(self, course_id: UUID) -> list[BasicInfoDTO]:
        """Выбирает modules by id course из хранилища для использования в бизнес-логике."""
        modules_stmt = (
            select(
                ModuleOrm.id,
                ModuleOrm.title,
                ModuleOrm.rank,
            )
            .where(ModuleOrm.course_id == course_id)
            .order_by(
                ModuleOrm.rank,
                ModuleOrm.id,
            )
        )
        modules_result = await self._session.execute(modules_stmt)

        return [
            BasicInfoDTO(
                id=row.id,
                title=row.title,
                rank=row.rank,
            )
            for row in modules_result.all()
        ]

    def _assignment_types(self) -> ColumnElement[list[str]]:
        settings = self.model.assignment_settings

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
                AssignmentOrm.unit_id == CourseOrm.id,
                AssignmentOrm.status == AssignmentStatus.PUBLISHED.value,
                AssignmentOrm.deleted_at.is_(None),
                AssignmentVersionOrm.version == CourseOrm.version,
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
            .correlate(CourseOrm)
            .scalar_subquery()
            .label("assignment_types")
        )

    async def get_by_id_basic_info(self, uid: UUID) -> CourseBasicInfoDTO | None:
        """Получает by id basic info, чтобы вызывающий код работал через единый интерфейс."""
        course_stmt = select(
            self.model.id,
            self.model.title,
            self.model.description,
            self.model.difficulty,
            self.model.tags,
            self.model.learning_objectives,
            self.model.course_settings,
            self.model.assignment_settings,
            self._assignment_types(),
        ).where(self.model.id == uid)

        course_result = await self._session.execute(course_stmt)
        course_row = course_result.one_or_none()

        if course_row is None:
            return None

        modules = await self.select_modules_by_id_course(uid)

        return self.model_mapper.basic_info_mapper(course_row, modules)  # type: ignore

    async def read_course_version(self, uid: UUID) -> int | None:
        stmt = select(self.model.version).where(
            self.model.id == uid,
            self.model.deleted_at.is_(None),
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_course_status(
        self,
        course_id: UUID,
        user_id: UUID,
    ) -> CourseStatus | None:
        """Получает статус курса по его идентификатору."""
        stmt = select(self.model.status).where(
            self.model.id == course_id,
            self.model.creator_id == user_id,
        )

        result = await self._session.execute(stmt)

        return result.scalar_one_or_none()

    async def find_members(
        self,
        course_id: UUID,
        pagination: Pagination,
    ) -> Page[Course]:
        """Для расширения логики фильтрации можно переопределить в дочерних классах."""

        stmt = (
            select(self.model.members)
            .order_by(self.model.created_at.desc())
            .where(self.model.id == course_id)
        )

        return await paginate(
            session=self._session,
            model=self.model,
            stmt=stmt,  # pyright: ignore[reportArgumentType]
            pagination=pagination,
            mapper=self.data_mapper.from_model,
        )

    async def read_course_ownership(self, uid: UUID) -> tuple[UUID, UUID, int] | None:
        """Получает существующую запись по идентификатору или заданным параметрам."""
        stmt = select(self.model.creator_id, self.model.version).where(self.model.id == uid)
        result = (await self._session.execute(stmt)).one_or_none()

        if result is None:
            return None
        return uid, result.creator_id, result.version

    async def read_assignment_context(self, uid: UUID) -> dict[str, Any] | None:
        course = (
            (
                await self._session.execute(
                    select(
                        self.model.title,
                        self.model.description,
                        self.model.difficulty,
                        self.model.tags,
                        self.model.learning_objectives,
                    ).where(self.model.id == uid)
                )
            )
            .mappings()
            .one_or_none()
        )
        if course is None:
            return None

        modules_stmt = (
            select(ModuleOrm.title, ModuleOrm.description, ModuleOrm.learning_objectives)
            .where(ModuleOrm.course_id == uid, ModuleOrm.deleted_at.is_(None))
            .order_by(ModuleOrm.rank, ModuleOrm.id)
        )
        modules = (await self._session.execute(modules_stmt)).mappings()

        return {
            "course": {**course, "difficulty": course["difficulty"].value},
            "modules": [dict(module) for module in modules],
        }
