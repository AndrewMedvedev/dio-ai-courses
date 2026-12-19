from uuid import UUID

from pydantic import BaseModel, Field

from src.courses.domain.knowledge.enums import DocumentNodeType, DocumentPurpose


class LibraryItem(BaseModel):
    document_id: UUID
    purpose: DocumentPurpose = DocumentPurpose.GENERAL
    priority: int = Field(default=0, ge=0, le=100)
    is_required: bool = False
    title: str | None


class DocumentOutlineNode(BaseModel):
    ref: str
    parent_ref: str | None
    path: str
    id: UUID
    parent_node_id: UUID | None
    root_id: UUID
    title: str | None
    depth: int
    position: int
    subtree_token_count: int
    has_children: bool
    has_content: bool


class DocumentContentNode(BaseModel):
    ref: str
    path: str
    page: int | None
    id: UUID
    parent_node_id: UUID | None
    root_id: UUID
    node_type: DocumentNodeType
    title: str | None
    content: str | None
    depth: int
    position: int


class DocumentMatch(BaseModel):
    section_id: UUID
    ref: str
    source_ref: str
    page: int | None
    path: str
    document: str
    section: str | None
    excerpt: str | None
    section_offset: int
