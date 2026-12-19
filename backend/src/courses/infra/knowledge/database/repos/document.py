from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page, Sort
from ddf.infra.database.sqlalchemy import SqlAlchemyRepository
from ddf.infra.database.sqlalchemy.utils import paginate
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import aliased

from src.courses.application.knowledge.dtos import (
    DocumentContentNode,
    DocumentMatch,
    DocumentOutlineNode,
)
from src.courses.application.knowledge.repos.document import SearchScope
from src.courses.domain.knowledge.entities import Document
from src.courses.domain.knowledge.enums import DocumentNodeType
from src.shared.application.dtos import BaseQueryParamFilters

from ..mappers import DocumentMapper
from ..models import DocumentOrm


class SqlDocumentRepository(SqlAlchemyRepository[Document, DocumentOrm]):
    model = DocumentOrm
    data_mapper = DocumentMapper

    async def find_tocs(
        self,
        owner_id: UUID,
        pagination: OffsetPagination,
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
            .order_by(self.model.created_at, self.model.id)
        )

        return await paginate(
            session=self._session,
            model=self.model,
            stmt=stmt,
            pagination=pagination,
            from_model=self.data_mapper.from_model,
            sort=Sort(field="created_at", direction="asc"),
        )

    async def find_headings(
        self,
        owner_id: UUID,
        parent_id: UUID,
        pagination: OffsetPagination,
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
            .order_by(self.model.position, self.model.id)
        )

        return await paginate(
            session=self._session,
            model=self.model,
            stmt=stmt,
            pagination=pagination,
            from_model=self.data_mapper.from_model,
            sort=Sort(field="position", direction="asc"),
        )

    async def find_text_chunks(
        self,
        owner_id: UUID,
        parent_id: UUID,
        pagination: OffsetPagination,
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
            .order_by(self.model.position, self.model.id)
        )

        return await paginate(
            session=self._session,
            model=self.model,
            stmt=stmt,
            pagination=pagination,
            from_model=self.data_mapper.from_model,
            sort=Sort(field="position", direction="asc"),
        )

    async def get_tocs(self, owner_id: UUID) -> list[Document]:
        """Возвращает корневые документы владельца."""
        result = await self._session.execute(
            select(self.model)
            .where(
                self.model.owner_id == owner_id,
                self.model.parent_node_id.is_(None),
                self.model.node_type == DocumentNodeType.TOC,
            )
            .order_by(self.model.created_at, self.model.id)
        )

        return [self.data_mapper.from_model(model) for model in result.scalars().all()]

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
            .order_by(self.model.position, self.model.id)
        )

        return [self.data_mapper.from_model(model) for model in result.scalars().all()]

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
            .order_by(self.model.position, self.model.id)
        )

        return [self.data_mapper.from_model(model) for model in result.scalars().all()]

    def _library(self, owner_id: UUID):
        d = self.model
        return select(d).where(
            d.owner_id == owner_id,
            d.node_type == DocumentNodeType.TOC,
            d.parent_node_id.is_(None),
            d.deleted_at.is_(None),
            d.document_id == d.id,
        )

    def _visible(self, owner_id: UUID):
        library = self._library(owner_id).with_only_columns(self.model.id).correlate(None)
        return self.model.document_id.in_(library)

    async def get_catalog(self, owner_id: UUID, limit: int, offset: int) -> list[Document]:
        d = self.model
        stmt = (
            self._library(owner_id)
            .order_by(d.is_required.desc(), d.priority.desc(), d.created_at.desc(), d.id)
            .limit(limit)
            .offset(offset)
        )
        models = await self._session.scalars(stmt)
        return [self.data_mapper.from_model(model) for model in models]

    async def resolve(
        self,
        owner_id: UUID,
        refs: list[str],
        recursive: bool,
        *,
        include_text: bool = False,
    ) -> list[Document]:
        d = self.model
        result = await self._session.scalars(
            select(d)
            .where(
                d.owner_id == owner_id,
                self._visible(owner_id),
                d.deleted_at.is_(None),
                d.ref.in_(refs),
                True if include_text else d.node_type != DocumentNodeType.TEXT,
            )
            .order_by(d.document_id, d.preorder)
        )
        nodes = []
        for model in result:
            if (
                recursive
                and nodes
                and nodes[-1].document_id == model.document_id
                and nodes[-1].subtree_end >= model.preorder
            ):
                continue
            nodes.append(self.data_mapper.from_model(model))
        return nodes

    def _roots(self, owner_id: UUID, node_ids: list[UUID], *, include_text: bool = False):
        d = self.model
        return (
            select(d.id, d.document_id, d.preorder, d.subtree_end, d.depth)
            .where(
                d.owner_id == owner_id,
                self._visible(owner_id),
                d.deleted_at.is_(None),
                d.id.in_(node_ids),
                True if include_text else d.node_type != DocumentNodeType.TEXT,
            )
            .cte()
        )

    async def get_outline(
        self,
        owner_id: UUID,
        node_ids: list[UUID],
        depth: int,
        limit: int,
        offset: int = 0,
    ) -> list[DocumentOutlineNode]:
        d = self.model
        roots = self._roots(owner_id, node_ids)
        r = roots.c
        child, parent = aliased(d), aliased(d)

        def has(kind: DocumentNodeType):
            return (
                select(1)
                .where(
                    child.owner_id == owner_id,
                    child.document_id == d.document_id,
                    child.parent_node_id == d.id,
                    child.node_type == kind,
                    child.deleted_at.is_(None),
                )
                .correlate(d)
                .exists()
            )

        level = d.depth - r.depth
        ordinal = func.row_number().over(partition_by=(level, r.id), order_by=d.preorder)
        stmt = (
            select(
                d.id,
                d.ref,
                d.path,
                parent.ref.label("parent_ref"),
                d.parent_node_id,
                r.id.label("root_id"),
                d.title,
                d.position,
                level.label("depth"),
                d.subtree_token_count,
                has(DocumentNodeType.HEADING).label("has_children"),
                has(DocumentNodeType.TEXT).label("has_content"),
            )
            .join_from(
                d,
                roots,
                and_(
                    d.document_id == r.document_id, d.preorder.between(r.preorder, r.subtree_end)
                ),
            )
            .outerjoin(
                parent,
                and_(
                    parent.id == d.parent_node_id,
                    parent.owner_id == owner_id,
                    parent.document_id == d.document_id,
                ),
            )
            .where(
                d.owner_id == owner_id,
                d.deleted_at.is_(None),
                level <= depth,
                d.node_type.in_([DocumentNodeType.TOC, DocumentNodeType.HEADING]),
            )
            .order_by(level, ordinal, r.id)
            .offset(offset)
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return [DocumentOutlineNode(**row) for row in result.mappings()]

    async def get_subtree_content(
        self,
        owner_id: UUID,
        node_ids: list[UUID],
        recursive: bool,
        limit: int,
        offset: int = 0,
    ) -> list[DocumentContentNode]:
        d = self.model
        roots = self._roots(owner_id, node_ids, include_text=True)
        r = roots.c
        stmt = (
            select(
                d.id,
                d.ref,
                d.path,
                d.page,
                d.parent_node_id,
                r.id.label("root_id"),
                d.node_type,
                d.title,
                d.content,
                d.position,
                (d.depth - r.depth).label("depth"),
            )
            .join_from(
                d,
                roots,
                and_(
                    d.document_id == r.document_id, d.preorder.between(r.preorder, r.subtree_end)
                ),
            )
            .where(d.owner_id == owner_id, d.deleted_at.is_(None))
            .order_by(d.document_id, d.preorder)
            .limit(limit)
        )
        if not recursive:
            stmt = stmt.where(
                or_(
                    d.id == r.id,
                    and_(
                        d.parent_node_id == r.id,
                        d.node_type == DocumentNodeType.TEXT,
                    ),
                )
            )
        if recursive and len(node_ids) == 1:
            stmt = stmt.where(d.preorder >= r.preorder + offset)
        else:
            stmt = stmt.offset(offset)
        result = await self._session.execute(stmt)
        return [DocumentContentNode(**row) for row in result.mappings()]

    async def create_tree(self, nodes: list[Document]) -> None:
        self._session.add_all(self.data_mapper.to_model(node) for node in nodes)
        await self._session.flush()

    async def search_documents(
        self,
        owner_id: UUID,
        query: str,
        node_ids: list[UUID] | None,
        limit: int,
        offset: int = 0,
        *,
        scope: SearchScope = "all",
    ) -> list[DocumentMatch]:
        d = self.model
        book, section, following = aliased(d), aliased(d), aliased(d)
        terms = func.plainto_tsquery("simple", query)
        russian = func.plainto_tsquery("russian", query)
        section_id = case((d.node_type == DocumentNodeType.TEXT, d.parent_node_id), else_=d.id)
        exact = func.coalesce(d.title, d.content).icontains(query, autoescape=True)
        score = (
            func.ts_rank_cd(d.search_vector, terms)
            + func.ts_rank_cd(d.search_vector, russian)
            + case((d.title.is_not(None), 2), else_=0)
            + case((exact, 1), else_=0)
        )
        base = select(
            d.id,
            d.document_id,
            score.label("score"),
            func.row_number()
            .over(partition_by=section_id, order_by=(score.desc(), d.preorder))
            .label("pos"),
        ).where(d.owner_id == owner_id, d.deleted_at.is_(None), self._visible(owner_id))
        if scope == "titles":
            base = base.where(d.title.is_not(None))
        elif scope == "content":
            base = base.where(d.node_type == DocumentNodeType.TEXT)
        if node_ids is not None:
            r = self._roots(owner_id, node_ids).c
            base = base.where(
                select(1)
                .where(
                    r.document_id == d.document_id,
                    d.preorder.between(r.preorder, r.subtree_end),
                )
                .correlate(d)
                .exists()
            )

        async def fetch(condition):
            hits = base.where(condition).subquery()
            order = (hits.c.score.desc(), hits.c.id)
            per_book = func.row_number().over(partition_by=hits.c.document_id, order_by=order)
            best = (
                select(hits.c.id, hits.c.score, per_book.label("ordinal"))
                .where(
                    hits.c.pos == 1,
                )
                .subquery()
            )
            stmt = (
                select(
                    section.id.label("section_id"),
                    section.ref,
                    d.ref.label("source_ref"),
                    d.path,
                    d.page,
                    book.title.label("document"),
                    section.title.label("section"),
                    case(
                        (
                            d.content.is_not(None),
                            d.search_prefix
                            + d.content
                            + func.coalesce(func.left(following.content, 200), ""),
                        )
                    ).label("excerpt"),
                    (d.preorder - section.preorder).label("section_offset"),
                )
                .select_from(d)
                .join(best, best.c.id == d.id)
                .join(
                    book,
                    and_(
                        book.id == d.document_id,
                        book.owner_id == owner_id,
                        book.node_type == DocumentNodeType.TOC,
                        book.deleted_at.is_(None),
                    ),
                )
                .join(
                    section,
                    and_(
                        section.id == section_id,
                        section.document_id == d.document_id,
                        section.owner_id == owner_id,
                        section.deleted_at.is_(None),
                    ),
                )
                .outerjoin(
                    following,
                    and_(
                        following.owner_id == owner_id,
                        following.document_id == d.document_id,
                        following.parent_node_id == d.parent_node_id,
                        following.position == d.position + 1,
                        following.node_type == DocumentNodeType.TEXT,
                        following.deleted_at.is_(None),
                    ),
                )
                .order_by(best.c.ordinal, best.c.score.desc(), d.id)
                .offset(offset)
                .limit(limit)
            )
            result = await self._session.execute(stmt)
            return [DocumentMatch(**row) for row in result.mappings()]

        indexed = or_(d.search_vector.bool_op("@@")(terms), d.search_vector.bool_op("@@")(russian))
        if offset:
            has_indexed = await self._session.scalar(select(base.where(indexed).exists()))
            return await fetch(indexed if has_indexed else exact)
        return await fetch(indexed) or await fetch(exact)
