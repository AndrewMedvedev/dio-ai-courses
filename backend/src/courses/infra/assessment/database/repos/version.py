from uuid import UUID

from ddf.infra.database.sqlalchemy.repository import SqlAlchemyRepository
from sqlalchemy import select

from src.courses.domain.assessment.entities import AssignmentVersion
from src.courses.infra.assessment.database.repos.assignment import in_course_units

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
        stmt = select(self.model).where(
            self.model.id == version_id,
            self.model.assignment_id == assignment_id,
            self.model.deleted_at.is_(None),
        )
        model = await self._session.scalar(stmt)
        return None if model is None else self.data_mapper.from_model(model)

    async def read_at_course_version(
        self,
        assignment_id: UUID,
        course_version: int,
    ) -> AssignmentVersion | None:
        stmt = (
            select(self.model)
            .where(
                self.model.assignment_id == assignment_id,
                self.model.version == course_version,
                self.model.deleted_at.is_(None),
            )
            .with_for_update(read=True)
        )
        model = await self._session.scalar(stmt)
        return None if model is None else self.data_mapper.from_model(model)

    async def read_for_course(
        self,
        version_id: UUID,
        course_id: UUID,
    ) -> AssignmentVersion | None:
        stmt = (
            select(self.model)
            .join(AssignmentOrm, self.model.assignment_id == AssignmentOrm.id)
            .where(
                self.model.id == version_id,
                self.model.deleted_at.is_(None),
                AssignmentOrm.deleted_at.is_(None),
                in_course_units(course_id),
            )
        )
        model = await self._session.scalar(stmt)
        return None if model is None else self.data_mapper.from_model(model)
