import logging
from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page, create_page
from ddf.infra.database.sqlalchemy.repository import SqlAlchemyRepository
from sqlalchemy import exists, func, select

from src.courses.domain.enrollment.entities import (
    Member,
)
from src.courses.domain.enrollment.vo import (
    MemberRole,
)

from ..mappers import (
    MemberMapper,
)
from ..models import MemberOrm

logger = logging.getLogger(__name__)


class SqlMemberRepository(SqlAlchemyRepository[Member, MemberOrm]):
    model = MemberOrm
    data_mapper = MemberMapper  # pyright: ignore[reportAssignmentType]

    async def read_with_course_id(self, user_id: UUID, course_id: UUID) -> Member | None:
        """Получает существующую запись по идентификатору или заданным параметрам."""
        stmt = select(self.model).where(
            self.model.user_id == user_id,
            self.model.course_id == course_id,
        )
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        return None if model is None else self.data_mapper.from_model(model)

    async def exists(self, user_id: UUID, course_id: UUID) -> bool:
        stmt = select(
            exists().where(
                self.model.user_id == user_id,
                self.model.course_id == course_id,
            )
        )
        result = await self._session.scalar(stmt)
        return bool(result)

    async def find_by_course(
        self,
        course_id: UUID,
        pagination: OffsetPagination,
    ) -> Page[Member]:
        """Получает студентов, записанных на курс, с пагинацией."""
        member = self.model
        stmt = select(member).where(member.course_id == course_id)

        total = await self._session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        if pagination.offset >= total:
            return create_page(pagination, [], total=total)

        result = await self._session.scalars(
            stmt.order_by(member.created_at.desc(), member.id.desc())
            .offset(pagination.offset)
            .limit(pagination.size)
        )
        items = [self.data_mapper.from_model(row) for row in result]
        return create_page(pagination, items, total=total)

    async def read_role(self, user_id: UUID, course_id: UUID) -> MemberRole | None:
        """Получает существующую запись по идентификатору или заданным параметрам."""
        stmt = select(self.model.role).where(
            self.model.user_id == user_id,
            self.model.course_id == course_id,
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()
