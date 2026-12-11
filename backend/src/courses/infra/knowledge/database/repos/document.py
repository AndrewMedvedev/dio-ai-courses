from uuid import UUID

from sqlalchemy import select

from src.courses.domain.knowledge.entities import Document
from src.courses.domain.knowledge.enums import DocumentNodeType
from src.shared.application.dtos import BaseQueryParamFilters, Page, Pagination
from src.shared.infra.database.repos.sqlalchemy import (
    SqlAlchemyRepository,
    paginate,
)

from ..mappers import DocumentMapper
from ..models import DocumentOrm


class SqlDocumentRepository(
    SqlAlchemyRepository[Document, DocumentOrm],
):
    model = DocumentOrm
    model_mapper = DocumentMapper  # type: ignore

    async def find_tocs(
        self,
        owner_id: UUID,
        pagination: Pagination,
        filters: BaseQueryParamFilters | None = None,
    ) -> Page[Document]:
        """Для расширения логики фильтрации можно переопределить в дочерних классах."""

        stmt = (
            select(self.model)
            .where(
                self.model.owner_id == owner_id,
                self.model.parent_node_id.is_(None),
                self.model.node_type == DocumentNodeType.TOC,
            )
            .order_by(
                self.model.created_at,
                self.model.id,
            )
        )

        return await paginate(
            session=self._session,
            model=self.model,
            stmt=stmt,
            pagination=pagination,
            mapper=self.model_mapper.from_model,
        )

    async def find_headings(
        self,
        owner_id: UUID,
        parent_id: UUID,
        pagination: Pagination,
        filters: BaseQueryParamFilters | None = None,
    ) -> Page[Document]:
        """Для расширения логики фильтрации можно переопределить в дочерних классах."""

        stmt = (
            select(self.model)
            .where(
                self.model.owner_id == owner_id,
                self.model.parent_node_id == parent_id,
                self.model.node_type == DocumentNodeType.HEADING,
            )
            .order_by(
                self.model.position,
                self.model.id,
            )
        )

        return await paginate(
            session=self._session,
            model=self.model,
            stmt=stmt,
            pagination=pagination,
            mapper=self.model_mapper.from_model,
        )

    async def find_text_chunks(
        self,
        owner_id: UUID,
        parent_id: UUID,
        pagination: Pagination,
        filters: BaseQueryParamFilters | None = None,
    ) -> Page[Document]:
        """Для расширения логики фильтрации можно переопределить в дочерних классах."""

        stmt = (
            select(self.model)
            .where(
                self.model.owner_id == owner_id,
                self.model.parent_node_id == parent_id,
                self.model.node_type == DocumentNodeType.TEXT,
            )
            .order_by(
                self.model.position,
                self.model.id,
            )
        )

        return await paginate(
            session=self._session,
            model=self.model,
            stmt=stmt,
            pagination=pagination,
            mapper=self.model_mapper.from_model,
        )

    async def get_tocs(
        self,
        owner_id: UUID,
    ) -> list[Document]:
        """Возвращает корневые документы владельца."""
        result = await self._session.execute(
            select(self.model)
            .where(
                self.model.owner_id == owner_id,
                self.model.parent_node_id.is_(None),
                self.model.node_type == DocumentNodeType.TOC,
            )
            .order_by(
                self.model.created_at,
                self.model.id,
            )
        )

        return [self.model_mapper.from_model(model) for model in result.scalars().all()]

    async def get_headings(
        self,
        owner_id: UUID,
        parent_id: UUID,
    ) -> list[Document]:
        """
        Возвращает непосредственные дочерние заголовки узла.

        `parent_id` может указывать как на TOC-корень, так и на
        вложенный HEADING.
        """
        result = await self._session.execute(
            select(self.model)
            .where(
                self.model.owner_id == owner_id,
                self.model.parent_node_id == parent_id,
                self.model.node_type == DocumentNodeType.HEADING,
            )
            .order_by(
                self.model.position,
                self.model.id,
            )
        )

        return [self.model_mapper.from_model(model) for model in result.scalars().all()]

    async def get_text_chunks(
        self,
        owner_id: UUID,
        parent_id: UUID,
    ) -> list[Document]:
        """
        Возвращает все непосредственные TEXT-узлы раздела.

        Метод возвращает список, потому что один раздел после chunking
        может содержать несколько текстовых узлов.
        """
        result = await self._session.execute(
            select(self.model)
            .where(
                self.model.owner_id == owner_id,
                self.model.parent_node_id == parent_id,
                self.model.node_type == DocumentNodeType.TEXT,
            )
            .order_by(
                self.model.position,
                self.model.id,
            )
        )

        return [self.model_mapper.from_model(model) for model in result.scalars().all()]
