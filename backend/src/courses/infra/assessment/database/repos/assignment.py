from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page, Sort
from ddf.infra.database.sqlalchemy.repository import SqlAlchemyRepository
from ddf.infra.database.sqlalchemy.utils import paginate
from sqlalchemy import ColumnElement, exists, select

from src.courses.domain.assessment.entities import Assignment
from src.courses.domain.assessment.enums import AssignmentStatus, AssignmentType, UnitType
from src.courses.infra.assessment.database.assignment_unit import assignment_course_version_id
from src.courses.infra.catalog.database.models import (
    CourseOrm,
    CourseVersionOrm,
)

from ..copy_assessments import COPY_ASSESSMENTS
from ..mappers import AssignmentMapper
from ..models import AssignmentOrm, AssignmentVersionOrm


def in_course_units(course_id: UUID) -> ColumnElement[bool]:
    return exists(
        select(CourseVersionOrm.id)
        .join(CourseOrm, CourseOrm.id == CourseVersionOrm.course_id)
        .where(
            CourseVersionOrm.id == assignment_course_version_id(),
            CourseVersionOrm.course_id == course_id,
            CourseVersionOrm.deleted_at.is_(None),
            CourseOrm.deleted_at.is_(None),
        )
        .correlate(AssignmentOrm)
    )


class SqlAssignmentRepository(SqlAlchemyRepository[Assignment, AssignmentOrm]):
    model = AssignmentOrm
    data_mapper = AssignmentMapper  # pyright: ignore[reportAssignmentType]

    async def read(self, entity_id: UUID) -> Assignment | None:
        stmt = (
            select(self.model)
            .join(
                CourseVersionOrm,
                CourseVersionOrm.id == assignment_course_version_id(),
            )
            .join(CourseOrm, CourseOrm.id == CourseVersionOrm.course_id)
            .where(
                self.model.id == entity_id,
                self.model.deleted_at.is_(None),
                CourseVersionOrm.deleted_at.is_(None),
                CourseOrm.deleted_at.is_(None),
            )
        )

        model = await self._session.scalar(stmt)

        return self.data_mapper.from_model(model) if model is not None else None

    async def list_ids_for_unit(
        self,
        unit_id: UUID,
        unit_type: UnitType,
        assignment_type: AssignmentType,
    ) -> list[UUID]:
        has_active_version = exists(
            select(AssignmentVersionOrm.id)
            .where(
                AssignmentVersionOrm.assignment_id == self.model.id,
                AssignmentVersionOrm.deleted_at.is_(None),
            )
            .correlate(self.model)
        )

        stmt = select(self.model.id).where(
            self.model.unit_id == unit_id,
            self.model.unit_type == unit_type.value,
            self.model.type == assignment_type.value,
            self.model.status == AssignmentStatus.PUBLISHED.value,
            self.model.deleted_at.is_(None),
            has_active_version,
        )

        return list((await self._session.scalars(stmt)).all())

    async def copy_assessments(
        self,
        source_version_id: UUID,
        target_version_id: UUID,
    ) -> None:
        await self._session.execute(
            COPY_ASSESSMENTS,
            {
                "src": source_version_id,
                "new_ver": target_version_id,
            },
        )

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
            .join(
                CourseVersionOrm,
                CourseVersionOrm.id == assignment_course_version_id(),
            )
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

    async def read_course_organization_id(self, uid: UUID) -> UUID | None:
        stmt = (
            select(CourseOrm.organization_id)
            .select_from(self.model)
            .join(
                CourseVersionOrm,
                CourseVersionOrm.id == assignment_course_version_id(),
            )
            .join(CourseOrm, CourseOrm.id == CourseVersionOrm.course_id)
            .where(
                self.model.id == uid,
                self.model.deleted_at.is_(None),
                CourseVersionOrm.deleted_at.is_(None),
                CourseOrm.deleted_at.is_(None),
            )
        )

        return await self._session.scalar(stmt)

    async def list_for_unit(
        self, unit_id: UUID, unit_type: UnitType, pagination: OffsetPagination
    ) -> Page[Assignment]:
        stmt = select(self.model).where(
            self.model.unit_id == unit_id,
            self.model.unit_type == unit_type.value,
            self.model.deleted_at.is_(None),
        )
        return await paginate(
            session=self._session,
            model=self.model,
            stmt=stmt,
            pagination=pagination,
            from_model=self.data_mapper.from_model,
            sort=Sort(field="created_at", direction="desc"),
        )
