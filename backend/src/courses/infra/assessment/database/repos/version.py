from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page, Sort
from ddf.infra.database.sqlalchemy.repository import SqlAlchemyRepository
from ddf.infra.database.sqlalchemy.utils import paginate
from sqlalchemy import func, select

from src.courses.domain.assessment.entities import AssignmentVersion
from src.courses.infra.assessment.database.assignment_unit import assignment_course_version_id
from src.courses.infra.assessment.database.repos.assignment import in_course_units
from src.courses.infra.catalog.database.models import CourseVersionOrm

from ..mappers import (
    AssignmentVersionMapper,
)
from ..models import AssignmentOrm, AssignmentVersionOrm


class SqlAssignmentVersionRepository(
    SqlAlchemyRepository[AssignmentVersion, AssignmentVersionOrm]
):
    model = AssignmentVersionOrm
    data_mapper = AssignmentVersionMapper  # pyright: ignore[reportAssignmentType]

    async def read_with_assignment_id(
        self,
        assignment_id: UUID,
        version_id: UUID,
    ) -> AssignmentVersion | None:
        stmt = (
            select(self.model)
            .join(AssignmentOrm, AssignmentOrm.id == self.model.assignment_id)
            .join(
                CourseVersionOrm,
                CourseVersionOrm.id == assignment_course_version_id(),
            )
            .where(
                self.model.id == version_id,
                self.model.assignment_id == assignment_id,
                self.model.deleted_at.is_(None),
                AssignmentOrm.deleted_at.is_(None),
                CourseVersionOrm.deleted_at.is_(None),
            )
        )
        model = await self._session.scalar(stmt)
        return None if model is None else self.data_mapper.from_model(model)

    async def read_latest_version(self, assignment_id: UUID) -> AssignmentVersion | None:
        stmt = (
            select(self.model)
            .where(
                self.model.assignment_id == assignment_id,
                self.model.deleted_at.is_(None),
            )
            .order_by(self.model.version.desc())
            .limit(1)
            .with_for_update(read=True)
        )
        model = await self._session.scalar(stmt)
        return None if model is None else self.data_mapper.from_model(model)

    async def next_number(self, assignment_id: UUID) -> int:
        current = await self._session.scalar(
            select(func.max(self.model.version)).where(self.model.assignment_id == assignment_id)
        )
        return (current or 0) + 1

    async def read_for_course(
        self,
        version_id: UUID,
        course_id: UUID,
    ) -> AssignmentVersion | None:
        stmt = (
            select(self.model)
            .join(AssignmentOrm, self.model.assignment_id == AssignmentOrm.id)
            .join(
                CourseVersionOrm,
                CourseVersionOrm.id == assignment_course_version_id(),
            )
            .where(
                self.model.id == version_id,
                self.model.deleted_at.is_(None),
                AssignmentOrm.deleted_at.is_(None),
                CourseVersionOrm.deleted_at.is_(None),
                in_course_units(course_id),
            )
        )
        model = await self._session.scalar(stmt)
        return None if model is None else self.data_mapper.from_model(model)

    async def list_for_assignment(
        self, assignment_id: UUID, pagination: OffsetPagination
    ) -> Page[AssignmentVersion]:
        stmt = select(self.model).where(
            self.model.assignment_id == assignment_id,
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
