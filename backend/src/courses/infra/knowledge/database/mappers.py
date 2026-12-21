# pyright: reportArgumentType=false, reportAttributeAccessIssue=false

from ddf.infra.database.sqlalchemy.data_mapper import DataMapper
from sqlalchemy import RowMapping

from src.courses.application.knowledge.dtos import DocumentFragment, DocumentMatch
from src.courses.domain.knowledge.entities import Document

from .models import DocumentOrm


class DocumentMapper(DataMapper[Document, DocumentOrm]):
    @staticmethod
    def from_match_row(row: RowMapping) -> DocumentMatch:
        def neighbor(prefix: str) -> DocumentFragment | None:
            ref = row[f"{prefix}_ref"]
            text = row[f"{prefix}_text"]
            if not ref or not text:
                return None
            return DocumentFragment(ref=ref, page=row[f"{prefix}_page"], text=text)

        return DocumentMatch(
            topics=row["topics"],
            path=row["path"],
            fragment=DocumentFragment(
                ref=row["source_ref"], page=row["page"], text=row["excerpt"]
            ),
            previous=neighbor("previous"),
            next=neighbor("next"),
        )

    @staticmethod
    def from_model(model: DocumentOrm) -> Document:
        return Document(
            id=model.id,
            created_at=model.created_at,
            updated_at=model.updated_at,
            owner_id=model.owner_id,
            parent_node_id=model.parent_node_id,
            node_type=model.node_type,
            position=model.position,
            title=model.title,
            content=model.content,
            document_id=model.document_id,
            depth=model.depth,
            preorder=model.preorder,
            subtree_end=model.subtree_end,
            token_count=model.token_count,
            subtree_token_count=model.subtree_token_count,
            summary=model.summary,
            ref=model.ref,
            path=model.path,
            page=model.page,
            warning=model.warning,
            search_prefix=model.search_prefix,
            purpose=model.purpose,
            priority=model.priority,
            is_required=model.is_required,
        )

    @staticmethod
    def to_model(entity: Document) -> DocumentOrm:
        return DocumentOrm(
            id=entity.id,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            owner_id=entity.owner_id,
            parent_node_id=entity.parent_node_id,
            node_type=entity.node_type,
            position=entity.position,
            title=entity.title,
            content=entity.content,
            document_id=entity.document_id,
            depth=entity.depth,
            preorder=entity.preorder,
            subtree_end=entity.subtree_end,
            token_count=entity.token_count,
            subtree_token_count=entity.subtree_token_count,
            summary=entity.summary,
            ref=entity.ref,
            path=entity.path,
            page=entity.page,
            warning=entity.warning,
            search_prefix=entity.search_prefix,
            purpose=entity.purpose,
            priority=entity.priority,
            is_required=entity.is_required,
        )
