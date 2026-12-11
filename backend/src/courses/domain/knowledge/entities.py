from dataclasses import dataclass
from uuid import UUID

from src.courses.domain.knowledge.enums import DocumentNodeType
from src.shared.domain.entities import Entity


@dataclass(kw_only=True, slots=True)
class Document(Entity):
    """Узел иерархического документа."""

    owner_id: UUID
    node_type: DocumentNodeType
    position: int = 0
    parent_node_id: UUID | None = None
    title: str | None = None
    content: str | None = None
