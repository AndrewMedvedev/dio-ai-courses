import logging
from uuid import UUID

from ddf.application.dsl import Condition
from ddf.application.dtos.sorting import Sort, parse_sort_query_param
from ddf.infra.database.sqlalchemy import SqlAlchemyRepository
from ddf.infra.database.sqlalchemy.filters import compile_filter
from ddf.infra.database.sqlalchemy.utils import apply_sorting
from sqlalchemy import select

from src.courses.application.learning.dtos.theory_session import LessonTheorySessionFilters
from src.courses.domain.learning.entities import (
    LessonTheorySession,
)

from ..mappers import LessonTheorySessionMapper
from ..models import LessonTheorySessionOrm

logger = logging.getLogger(__name__)


class SqlLessonTheorySessionRepository(
    SqlAlchemyRepository[LessonTheorySession, LessonTheorySessionOrm]
):
    model = LessonTheorySessionOrm
    data_mapper = LessonTheorySessionMapper

    async def find(
        self,
        *,
        lesson_id: UUID,
        member_id: UUID,
        filters: LessonTheorySessionFilters | None = None,
    ) -> list[LessonTheorySession]:
        stmt = select(self.model).where(
            self.model.lesson_id == lesson_id,
            self.model.member_id == member_id,
        )

        if filters:
            conditions: list[Condition] = []
            if filters.created_from is not None:
                conditions.append(
                    Condition(field="created_at", op="$gte", value=filters.created_from),
                )
            if filters.created_to is not None:
                conditions.append(
                    Condition(field="created_at", op="$lt", value=filters.created_to),
                )
            stmt = stmt.where(
                *(compile_filter(self.model, condition, {"created_at"}) for condition in conditions)
            )

        sort = (
            parse_sort_query_param(filters.sort)
            if filters and filters.sort
            else Sort(field="created_at", direction="asc")
        )
        stmt = apply_sorting(stmt, self.model, sort)

        result = await self._session.execute(stmt)

        return [self.data_mapper.from_model(model) for model in result.scalars().all()]
