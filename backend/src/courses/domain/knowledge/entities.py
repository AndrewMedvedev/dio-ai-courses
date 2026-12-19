from dataclasses import dataclass
from uuid import UUID

from ddf.domain.models import Entity

from src.courses.domain.knowledge.enums import DocumentNodeType


@dataclass(kw_only=True, slots=True)
class Document(Entity):
    """Узел иерархического документа."""

    owner_id: UUID
    node_type: DocumentNodeType
    position: int = 0
    parent_node_id: UUID | None = None
    title: str | None = None
    content: str | None = None
    document_id: UUID
    depth: int = 0
    preorder: int = 0
    subtree_end: int = 0
    token_count: int = 0
    subtree_token_count: int = 0
    summary: str | None = None
    ref: str
    path: str = ""
    page: int | None = None
    warning: str | None = None
    search_prefix: str = ""
    purpose: str = "general"
    priority: int = 0
    is_required: bool = False
