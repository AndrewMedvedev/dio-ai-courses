from uuid import UUID

from ddf.domain.models import Entity
from ddf.infra.database.sqlalchemy import Base, repository
from sqlalchemy import exists, select


class SqlAlchemyRepository[EntityT: Entity, ModelT: Base](
    repository.SqlAlchemyRepository[EntityT, ModelT]
):
    async def exists(self, uid: UUID) -> bool:
        stmt = select(exists().where(self.model.id == uid))
        return bool(await self._session.scalar(stmt))
