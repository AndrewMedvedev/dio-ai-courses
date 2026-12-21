from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page, Sort
from ddf.infra.database.sqlalchemy import SqlAlchemyRepository
from ddf.infra.database.sqlalchemy.utils import paginate
from sqlalchemy import (
    ColumnElement,
    Select,
    Subquery,
    and_,
    case,
    func,
    literal,
    or_,
    select,
    union_all,
)
from sqlalchemy.orm import aliased
from sqlalchemy.sql.selectable import CTE, ScalarSelect

from src.courses.application.knowledge.dtos import (
    DocumentMatch,
    DocumentOutlineNode,
    DocumentQuery,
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

    def _library(self, owner_id: UUID) -> Select[tuple[DocumentOrm]]:
        d = self.model
        return select(d).where(
            d.owner_id == owner_id,
            d.node_type == DocumentNodeType.TOC,
            d.parent_node_id.is_(None),
            d.deleted_at.is_(None),
            d.document_id == d.id,
        )

    def _visible(self, owner_id: UUID) -> ColumnElement[bool]:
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

    def _roots(self, owner_id: UUID, node_ids: list[UUID]) -> CTE:
        d = self.model
        return (
            select(d.id, d.document_id, d.preorder, d.subtree_end, d.depth)
            .where(
                d.owner_id == owner_id,
                self._visible(owner_id),
                d.deleted_at.is_(None),
                d.id.in_(node_ids),
                d.node_type != DocumentNodeType.TEXT,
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

    async def create_tree(self, nodes: list[Document]) -> None:
        self._session.add_all(self.data_mapper.to_model(node) for node in nodes)
        await self._session.flush()

    async def search_documents(
        self,
        owner_id: UUID,
        queries: list[DocumentQuery],
        node_ids: list[UUID] | None,
        limit: int,
        offset: int = 0,
        *,
        previous_chars: int,
        next_chars: int,
        scope: SearchScope = "all",
    ) -> list[DocumentMatch]:
        is_text = self.model.node_type == DocumentNodeType.TEXT
        filters = self._search_filters(
            owner_id=owner_id, node_ids=node_ids, scope=scope, is_text=is_text
        )
        hits = self._search_hits(owner_id, queries, filters, is_text)
        page = self._search_page(hits, limit, offset)
        stmt = self._search_results(owner_id, page, previous_chars, next_chars, is_text)
        result = await self._session.execute(stmt)
        return [self.data_mapper.from_match_row(row) for row in result.mappings()]

    def _first_block(self, owner_id: UUID) -> ScalarSelect[UUID]:
        d = self.model
        block = aliased(d)
        return (
            select(block.id)
            .where(
                block.owner_id == owner_id,
                block.document_id == d.document_id,
                block.deleted_at.is_(None),
                block.node_type == DocumentNodeType.TEXT,
                block.preorder.between(d.preorder, d.subtree_end),
            )
            .order_by(block.preorder)
            .limit(1)
            .correlate(d)
            .scalar_subquery()
        )

    def _search_filters(
        self,
        owner_id: UUID,
        node_ids: list[UUID] | None,
        scope: SearchScope,
        is_text: ColumnElement[bool],
    ) -> list[ColumnElement[bool]]:
        d = self.model
        filters: list[ColumnElement[bool]] = [
            d.owner_id == owner_id,
            d.deleted_at.is_(None),
            self._visible(owner_id),
        ]
        if scope == "titles":
            filters.append(d.title.is_not(None))
        elif scope == "content":
            filters.append(is_text)
        if node_ids is not None:
            r = self._roots(owner_id, node_ids).c
            filters.append(
                select(1)
                .where(
                    r.document_id == d.document_id,
                    d.preorder.between(r.preorder, r.subtree_end),
                )
                .correlate(d)
                .exists()
            )
        return filters

    def _search_hits(
        self,
        owner_id: UUID,
        queries: list[DocumentQuery],
        filters: list[ColumnElement[bool]],
        is_text: ColumnElement[bool],
    ) -> Subquery:
        d = self.model
        first_block = self._first_block(owner_id)
        searches: list[Select] = []
        for topic, prepared in enumerate(queries, 1):
            query = prepared.text
            terms = func.plainto_tsquery("simple", query)
            russian = func.plainto_tsquery("russian", query)
            indexed = or_(
                d.search_vector.bool_op("@@")(terms), d.search_vector.bool_op("@@")(russian)
            )
            exact = func.coalesce(d.title, d.content).icontains(query, autoescape=True)
            score = (
                func.ts_rank_cd(d.search_vector, terms)
                + func.ts_rank_cd(d.search_vector, russian)
                + case((exact, 3), else_=0)
                + case((d.node_type == DocumentNodeType.HEADING, 2), (is_text, 1), else_=0)
            )
            # Keep substring fallback independent for each topic.
            has_hits = select(d.id).where(*filters, indexed).correlate(None).exists()
            candidates = select(
                literal(topic).label("topic"),
                case((is_text, d.id), else_=first_block).label("block_id"),
                score.label("score"),
            ).where(*filters)
            searches.extend((candidates.where(indexed), candidates.where(~has_hits, exact)))
            if prepared.fallback_terms:
                # Только лексемы без операторов tsquery. Полные совпадения всегда приоритетнее.
                has_exact = select(d.id).where(*filters, exact).correlate(None).exists()
                partial = func.to_tsquery("russian", " | ".join(prepared.fallback_terms))
                searches.append(
                    select(
                        literal(topic).label("topic"),
                        case((is_text, d.id), else_=first_block).label("block_id"),
                        func.ts_rank(d.search_vector, partial).label("score"),
                    ).where(
                        *filters, ~has_hits, ~has_exact, d.search_vector.bool_op("@@")(partial)
                    )
                )
        return union_all(*searches).subquery()

    @staticmethod
    def _search_page(hits: Subquery, limit: int, offset: int) -> Subquery:
        best = (
            select(hits.c.topic, hits.c.block_id, func.max(hits.c.score).label("score"))
            .group_by(hits.c.topic, hits.c.block_id)
            .subquery()
        )
        # Interleave topics so a frequent term cannot displace the other queries.
        ranked = (
            select(
                best.c.topic,
                best.c.block_id,
                func.row_number()
                .over(partition_by=best.c.topic, order_by=(best.c.score.desc(), best.c.block_id))
                .label("position"),
            )
            .where(best.c.block_id.is_not(None))
            .subquery()
        )
        return (
            select(
                ranked.c.block_id,
                func.array_agg(ranked.c.topic).label("topics"),
                func.min(ranked.c.position).label("pos"),
                func.min(ranked.c.topic).label("topic"),
            )
            .group_by(ranked.c.block_id)
            .order_by(func.min(ranked.c.position), func.min(ranked.c.topic), ranked.c.block_id)
            .offset(offset)
            .limit(limit)
            .subquery()
        )

    def _search_results(
        self,
        owner_id: UUID,
        page: Subquery,
        previous_chars: int,
        next_chars: int,
        is_text: ColumnElement[bool],
    ) -> Select:
        d = self.model
        previous, following = aliased(d), aliased(d)
        stmt = (
            select(
                page.c.topics,
                previous.ref.label("previous_ref"),
                previous.page.label("previous_page"),
                func.right(previous.content, previous_chars).label("previous_text"),
                following.ref.label("next_ref"),
                following.page.label("next_page"),
                func.left(following.content, next_chars).label("next_text"),
                d.ref.label("source_ref"),
                d.path,
                d.page,
                d.content.label("excerpt"),
            )
            .join_from(d, page, page.c.block_id == d.id)
            .where(d.owner_id == owner_id, d.deleted_at.is_(None), is_text)
            .order_by(page.c.pos, page.c.topic, d.id)
        )
        for sibling, delta in ((previous, -1), (following, 1)):
            stmt = stmt.outerjoin_from(
                d,
                sibling,
                and_(
                    sibling.owner_id == owner_id,
                    sibling.document_id == d.document_id,
                    sibling.parent_node_id == d.parent_node_id,
                    sibling.preorder == d.preorder + delta,
                    sibling.node_type == DocumentNodeType.TEXT,
                    sibling.deleted_at.is_(None),
                ),
            )
        return stmt
