from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page, create_page
from ddf.infra.database.sqlalchemy.repository import SqlAlchemyRepository
from sqlalchemy import exists, func, select

from src.courses.domain.assessment.entities import AssignmentEvaluation
from src.courses.domain.assessment.enums import EvaluationStatus, ExaminerType
from src.courses.infra.assessment.database.mappers import AssignmentEvaluationMapper
from src.courses.infra.assessment.database.models import AssignmentEvaluationOrm


class SqlAssignmentEvaluationRepository(
    SqlAlchemyRepository[AssignmentEvaluation, AssignmentEvaluationOrm]
):
    model = AssignmentEvaluationOrm
    data_mapper = AssignmentEvaluationMapper  # pyright: ignore[reportAssignmentType]

    async def find_completed(
        self,
        attempt_id: UUID,
        examiner_type: ExaminerType,
    ) -> list[AssignmentEvaluation]:
        stmt = (
            select(self.model)
            .where(
                self.model.attempt_id == attempt_id,
                self.model.examiner_type == examiner_type.value,
                self.model.status == EvaluationStatus.COMPLETED.value,
                self.model.completed_at.is_not(None),
                self.model.deleted_at.is_(None),
            )
            .order_by(self.model.completed_at.desc(), self.model.id)
        )
        return [self.data_mapper.from_model(model) for model in await self._session.scalars(stmt)]

    async def read_attempt_evaluations(
        self,
        attempt_id: UUID,
        pagination: OffsetPagination,
    ) -> Page[AssignmentEvaluation]:
        stmt = select(self.model).where(
            self.model.attempt_id == attempt_id,
            self.model.deleted_at.is_(None),
        )
        total = await self._session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        if pagination.offset >= total:
            return create_page(pagination, [], total=total)

        rows = await self._session.scalars(
            stmt.order_by(self.model.created_at.desc(), self.model.id.desc())
            .offset(pagination.offset)
            .limit(pagination.size)
        )
        return create_page(
            pagination,
            [self.data_mapper.from_model(row) for row in rows],
            total=total,
        )

    async def exist_with_examiner_and_attempt(
        self,
        examiner_id: UUID,
        attempt_id: UUID,
    ) -> bool:
        stmt = select(
            exists().where(
                self.model.attempt_id == attempt_id,
                self.model.examiner_id == examiner_id,
            )
        )
        return bool(await self._session.scalar(stmt))

    async def read_with_examiner_and_attempt(
        self,
        examiner_id: UUID,
        attempt_id: UUID,
    ) -> AssignmentEvaluation | None:
        stmt = (
            select(self.model)
            .where(
                self.model.attempt_id == attempt_id,
                self.model.examiner_id == examiner_id,
            )
            .order_by(self.model.completed_at.desc(), self.model.id)
        )
        model = await self._session.scalar(stmt)
        return None if model is None else self.data_mapper.from_model(model)
