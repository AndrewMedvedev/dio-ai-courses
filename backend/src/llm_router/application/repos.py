from typing import Any, Protocol

from collections.abc import Awaitable, Callable
from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page
from ddf.application.repositories import Repository

from src.llm_router.domain.entities import AIModel


class CacheAIModelsRepository(Protocol):
    async def __call__(
        self,
        func: Callable[..., Awaitable[Any]],
        ttl: int = 300,
        key: str = "ai_models",
        lock_timeout: int = 30,
        *args: Any,
        **kwargs: Any,
    ) -> Page:
        """Описывает вызываемый кэширующий обработчик списка AI-моделей."""
        ...


class AIModelRepository(Repository[AIModel]):
    async def read_fields(self, params: OffsetPagination) -> Page: ...

    async def get_by_id(self, model_id: UUID) -> AIModel | None: ...
