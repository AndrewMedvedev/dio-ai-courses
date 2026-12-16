import logging
from uuid import UUID

from ddf.application.dtos import CursorPagination, Page, Sort
from ddf.infra.database.sqlalchemy import SqlAlchemyRepository
from ddf.infra.database.sqlalchemy.utils import paginate
from sqlalchemy import and_, exists, select

from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.domain.enrollment.entities import (
    Member,
)
from src.courses.domain.enrollment.vo import (
    MemberRole,
)
from src.courses.infra.catalog.database.models import CourseOrm, CourseVersionOrm

from ..mappers import (
    MemberMapper,
)
from ..models import MemberOrm

logger = logging.getLogger(__name__)


class SqlMemberRepository(SqlAlchemyRepository[Member, MemberOrm]):
    model = MemberOrm
    data_mapper = MemberMapper

    async def read_with_course_id(self, user_id: UUID, course_id: UUID) -> Member | None:
        """Получает существующую запись по идентификатору или заданным параметрам."""
        stmt = select(self.model).where(
            self.model.user_id == user_id,
            self.model.course_id == course_id,
            self.model.deleted_at.is_(None),
        )
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        return None if model is None else self.data_mapper.from_model(model)

    async def read_active_student_for_course(
        self, user_id: UUID, course_id: UUID
    ) -> Member | None:
        stmt = (
            select(self.model)
            .join(CourseOrm, CourseOrm.id == self.model.course_id)
            .outerjoin(
                CourseVersionOrm,
                and_(
                    CourseVersionOrm.id == self.model.course_version_id,
                    CourseVersionOrm.course_id == self.model.course_id,
                ),
            )
            .where(
                self.model.user_id == user_id,
                self.model.course_id == course_id,
                self.model.role == MemberRole.STUDENT.value,
                self.model.deleted_at.is_(None),
                CourseOrm.deleted_at.is_(None),
                self.model.course_version_id.is_not(None),
                CourseVersionOrm.deleted_at.is_(None),
                CourseVersionOrm.status.in_(
                    (CourseVersionStatus.PUBLISHED.value, CourseVersionStatus.ARCHIVED.value)
                ),
            )
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return None if model is None else self.data_mapper.from_model(model)

    async def read_active_member_for_course(
        self, member_id: UUID, course_id: UUID
    ) -> Member | None:
        stmt = (
            select(self.model)
            .join(CourseOrm, CourseOrm.id == self.model.course_id)
            .join(
                CourseVersionOrm,
                and_(
                    CourseVersionOrm.id == self.model.course_version_id,
                    CourseVersionOrm.course_id == self.model.course_id,
                ),
            )
            .where(
                self.model.id == member_id,
                self.model.course_id == course_id,
                self.model.role == MemberRole.STUDENT.value,
                self.model.deleted_at.is_(None),
                CourseOrm.deleted_at.is_(None),
                CourseVersionOrm.deleted_at.is_(None),
                CourseVersionOrm.status.in_(
                    (CourseVersionStatus.PUBLISHED.value, CourseVersionStatus.ARCHIVED.value)
                ),
            )
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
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
        pagination: CursorPagination,
    ) -> Page[Member]:
        """Получает студентов, записанных на курс, с пагинацией."""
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
            sort=Sort(field="created_at", direction="desc"),
        )

    async def read_role(self, user_id: UUID, course_id: UUID) -> MemberRole | None:
        """Получает существующую запись по идентификатору или заданным параметрам."""
        stmt = select(self.model.role).where(
            self.model.user_id == user_id,
            self.model.course_id == course_id,
            self.model.deleted_at.is_(None),
        )
        result = await self._session.execute(stmt)
        role = result.scalar_one_or_none()
        return None if role is None else MemberRole(role)
