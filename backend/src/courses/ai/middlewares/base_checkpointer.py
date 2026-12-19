import logging

from ddf.application.repositories import Repository
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from src.llm_service import (
    BaseAgentMiddleware,
)

logger = logging.getLogger(__name__)


class BaseSqlCheckpointer[EntityT, SchemaT: BaseModel | None = None](BaseAgentMiddleware):
    def __init__(
        self,
        repo: Repository,
        session: AsyncSession,
    ) -> None:
        """Инициализирует объект и сохраняет зависимости, необходимые для дальнейшей работы."""
        self.repo = repo
        self.session = session

    async def _create(self, entity: EntityT) -> None:
        await self.repo.create(entity)
        await self.session.commit()

    async def _read(self, *args, **kwargs) -> EntityT | None:
        return await self.repo.read(*args, **kwargs)

    async def _update(self, entity: EntityT) -> None:
        await self.repo.update(entity)
        await self.session.commit()
