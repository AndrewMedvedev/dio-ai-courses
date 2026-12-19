from typing import Literal, Protocol

from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page
from ddf.application.repositories import Repository

from src.courses.application.knowledge.dtos import (
    DocumentContentNode,
    DocumentMatch,
    DocumentOutlineNode,
)
from src.courses.domain.knowledge.entities import Document
from src.shared.application.dtos import BaseQueryParamFilters

SearchScope = Literal["all", "titles", "content"]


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

    async def get_outline(
        self,
        owner_id: UUID,
        node_ids: list[UUID],
        depth: int,
        limit: int,
        offset: int = 0,
    ) -> list[DocumentOutlineNode]:
        """Возвращает структуру выбранных веток без текста."""
        ...

    async def get_subtree_content(
        self,
        owner_id: UUID,
        node_ids: list[UUID],
        recursive: bool,
        limit: int,
        offset: int = 0,
    ) -> list[DocumentContentNode]:
        """Возвращает содержимое выбранных веток в порядке документа."""
        ...

    async def get_catalog(self, owner_id: UUID, limit: int, offset: int) -> list[Document]: ...

    async def create_tree(self, nodes: list[Document]) -> None: ...

    async def search_documents(
        self,
        owner_id: UUID,
        query: str,
        node_ids: list[UUID] | None,
        limit: int,
        offset: int = 0,
        *,
        scope: SearchScope = "all",
    ) -> list[DocumentMatch]: ...

    async def resolve(
        self,
        owner_id: UUID,
        refs: list[str],
        recursive: bool,
        *,
        include_text: bool = False,
    ) -> list[Document]: ...
