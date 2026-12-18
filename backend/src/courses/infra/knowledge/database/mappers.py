# pyright: reportArgumentType=false, reportAttributeAccessIssue=false

from ddf.infra.database.sqlalchemy.data_mapper import DataMapper

from src.courses.domain.knowledge.entities import Document

from .models import DocumentOrm


class DocumentMapper(DataMapper[Document, DocumentOrm]):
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
        )
