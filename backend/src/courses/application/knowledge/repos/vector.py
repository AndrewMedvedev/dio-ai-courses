from typing import Any, Protocol

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class VectorSearchHit:
    payload: dict[str, Any]
    relevance: float


class VectorRepository(Protocol):
    async def create(
        self,
        text: str,
        metadata: dict[str, Any] | None = None,
        document_id: str | None = None,
    ) -> None: ...

    async def search(
        self,
        query: str,
        limit: int = 5,
        prefetch_limit: int = 25,
        metadata_filters: dict[str, Any] | None = None,
    ) -> list[VectorSearchHit]: ...
