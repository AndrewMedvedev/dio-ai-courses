from typing import Any

from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page, Sort
from ddf.application.exceptions import NotFoundError
from ddf.domain.exceptions import InvalidStateError
from ddf.infra.database.sqlalchemy import SqlAlchemyRepository
from ddf.infra.database.sqlalchemy.utils import paginate
from sqlalchemy import ColumnElement, String, case, func, select
from sqlalchemy.dialects.postgresql import array
from sqlalchemy.exc import IntegrityError

from src.courses.application.catalog.dtos.basic import BasicInfoDTO, CourseVersionBasicInfoDTO
from src.courses.application.catalog.dtos.settings import AssignmentSettingsDTO, CourseSettingsDTO
from src.courses.domain.assessment.enums import AssignmentStatus, AssignmentType, UnitType
from src.courses.domain.catalog.entities import CourseVersion
from src.courses.infra.assessment.database.models import AssignmentOrm, AssignmentVersionOrm
from src.courses.infra.catalog.database.copy_version import (
    COPY_MODULES_AND_LESSONS,
    COPY_VERSION,
    LOCK_COURSE,
    is_working_version_violation,
)

from ..mappers import CourseVersionMapper
from ..models import CourseOrm, CourseVersionOrm, ModuleOrm


class SqlCourseVersionRepository(SqlAlchemyRepository[CourseVersion, CourseVersionOrm]):
    model = CourseVersionOrm
    data_mapper = CourseVersionMapper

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
                    ).where(
                        self.model.id == uid,
                    )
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
                .where(ModuleOrm.course_version_id == uid)
                .order_by(ModuleOrm.rank, ModuleOrm.id)
            )
        ).mappings()
        return {"course": dict(course), "modules": [dict(module) for module in modules]}

    async def read_course_settings(self, uid: UUID) -> CourseSettingsDTO:
        stmt = select(self.model.course_settings).where(self.model.id == uid)
        result = await self._session.execute(stmt)
        settings = result.scalar_one_or_none()
        return CourseSettingsDTO.model_validate(settings)

    async def read_assignment_settings(self, uid: UUID) -> AssignmentSettingsDTO:
        stmt = select(self.model.assignment_settings).where(self.model.id == uid)
        result = await self._session.execute(stmt)
        settings = result.scalar_one_or_none()
        return AssignmentSettingsDTO.model_validate(settings)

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
                AssignmentOrm.unit_type == UnitType.COURSE_VERSION.value,
                AssignmentOrm.unit_id == CourseVersionOrm.id,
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
            .correlate(CourseVersionOrm)
            .scalar_subquery()
            .label("assignment_types")
        )

    async def get_by_id_basic_info(self, uid: UUID) -> CourseVersionBasicInfoDTO | None:
        result = await self._session.execute(
            select(self.model, self._assignment_types()).where(
                self.model.id == uid,
                self.model.deleted_at.is_(None),
            )
        )
        row = result.one_or_none()
        if row is None:
            return None

        version, assignment_types = row
        modules = await self._session.execute(
            select(ModuleOrm.id, ModuleOrm.title, ModuleOrm.rank)
            .where(ModuleOrm.course_version_id == uid)
            .order_by(ModuleOrm.rank, ModuleOrm.id)
        )
        return CourseVersionMapper.basic_info_mapper(
            version,
            [BasicInfoDTO.model_validate(module) for module in modules],
            list(assignment_types),
        )

    async def read_course_ownership(
        self,
        uid: UUID,
    ) -> tuple[UUID, UUID, UUID] | None:
        stmt = (
            select(
                CourseOrm.id.label("course_id"),
                CourseOrm.creator_id,
                self.model.id.label("course_version_id"),
            )
            .select_from(self.model)
            .join(CourseOrm, CourseOrm.id == self.model.course_id)
            .where(
                self.model.id == uid,
                self.model.deleted_at.is_(None),
                CourseOrm.deleted_at.is_(None),
            )
        )

        row = (await self._session.execute(stmt)).one_or_none()

        return (row.course_id, row.creator_id, row.course_version_id) if row is not None else None

    async def read_course_organization_id(self, uid: UUID) -> UUID | None:
        return await self._session.scalar(
            select(CourseOrm.organization_id)
            .join(self.model, self.model.course_id == CourseOrm.id)
            .where(
                self.model.id == uid,
                self.model.deleted_at.is_(None),
                CourseOrm.deleted_at.is_(None),
            )
        )

    async def read_with_course_id(self, course_id: UUID, version_id: UUID) -> CourseVersion | None:
        stmt = select(self.model).where(
            self.model.id == version_id,
            self.model.course_id == course_id,
            self.model.deleted_at.is_(None),
        )

        model = await self._session.scalar(stmt)
        return self.data_mapper.from_model(model) if model is not None else None

    async def working(self, course_id: UUID) -> CourseVersion | None:
        stmt = select(self.model).where(
            self.model.course_id == course_id,
            self.model.deleted_at.is_(None),
            self.model.status.in_(("draft", "in_generation")),
        )
        model = await self._session.scalar(stmt)
        return self.data_mapper.from_model(model) if model is not None else None

    async def list_for_course(
        self,
        course_id: UUID,
        pagination: OffsetPagination,
    ) -> Page[CourseVersion]:
        stmt = select(self.model).where(
            self.model.course_id == course_id,
            self.model.deleted_at.is_(None),
        )
        return await paginate(
            session=self._session,
            model=self.model,
            stmt=stmt,
            pagination=pagination,
            from_model=self.data_mapper.from_model,
            sort=Sort(field="version", direction="desc"),
        )

    async def next_number(self, course_id: UUID) -> int:
        current = await self._session.scalar(
            select(func.max(self.model.version)).where(self.model.course_id == course_id)
        )
        return (current or 0) + 1

    async def active_count(self, course_id: UUID) -> int:
        value = await self._session.scalar(
            select(func.count())
            .select_from(self.model)
            .where(
                self.model.course_id == course_id,
                self.model.deleted_at.is_(None),
            )
        )
        return int(value or 0)

    async def create_version_from(
        self,
        course_id: UUID,
        source_version_id: UUID,
        changelog: str | None = None,
    ) -> UUID:
        course = await self._session.scalar(LOCK_COURSE, {"cid": course_id})
        if course is None:
            raise NotFoundError("Active course not found")

        try:
            version_id = await self._session.scalar(
                COPY_VERSION,
                {
                    "cid": course_id,
                    "src": source_version_id,
                    "changelog": changelog,
                },
            )
        except IntegrityError as exc:
            if is_working_version_violation(exc):
                raise InvalidStateError("A working course version already exists") from exc
            raise

        if version_id is None:
            raise NotFoundError("Source course version not available")

        await self._session.execute(
            COPY_MODULES_AND_LESSONS,
            {"src": source_version_id, "new_ver": version_id},
        )

        return version_id
