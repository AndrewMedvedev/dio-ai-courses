from uuid import UUID

from ddf.domain.vo import Email
from ddf.infra.database.sqlalchemy import SqlAlchemyRepository
from sqlalchemy import exists, select

from src.iam.domain.entities import User
from src.iam.infra.database.mappers import UserMapper
from src.iam.infra.database.models import UserOrm


class SqlUserRepository(SqlAlchemyRepository[User, UserOrm]):
    model = UserOrm
    data_mapper = UserMapper  # pyright: ignore[reportAssignmentType]
    filter_whitelist = ("email", "username", "full_name")

    async def exists(self, uid: UUID) -> bool:
        stmt = select(exists().where(self.model.id == uid))
        return bool(await self._session.scalar(stmt))

    async def get_by_email(self, email: Email) -> User | None:
        stmt = select(self.model).where(
            (self.model.email == email.value) & (self.model.deleted_at.is_(None)),
        )
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        return self.data_mapper.from_model(model) if model else None
