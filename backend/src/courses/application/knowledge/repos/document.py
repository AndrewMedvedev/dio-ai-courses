from typing import Protocol

from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page
from ddf.application.repositories import Repository

from src.courses.domain.knowledge.entities import Document
from src.shared.application.dtos import BaseQueryParamFilters


class DocumentRepository(Repository[Document], Protocol):
    async def find_tocs(
        self,
        owner_id: UUID,
        pagination: OffsetPagination,
        filters: BaseQueryParamFilters | None = None,
    ) -> Page[Document]: ...

    async def find_headings(
        self,
        owner_id: UUID,
        parent_id: UUID,
        pagination: OffsetPagination,
        filters: BaseQueryParamFilters | None = None,
    ) -> Page[Document]: ...

    async def find_text_chunks(
        self,
        owner_id: UUID,
        parent_id: UUID,
        pagination: OffsetPagination,
        filters: BaseQueryParamFilters | None = None,
    ) -> Page[Document]: ...

    async def get_tocs(self, owner_id: UUID) -> list[Document]:
        """Возвращает корневые узлы документов владельца."""
        ...

    async def get_headings(self, owner_id: UUID, parent_id: UUID) -> list[Document]:
        """Возвращает непосредственные дочерние разделы узла."""
        ...

    async def get_text_chunks(self, owner_id: UUID, parent_id: UUID) -> list[Document]:
        """Возвращает текстовые chunks непосредственного узла."""
        ...
