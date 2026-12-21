from uuid import UUID

from pydantic import BaseModel, Field

from src.courses.domain.knowledge.enums import DocumentPurpose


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


class DocumentQuery(BaseModel):
    text: str
    fallback_terms: list[str]


class DocumentFragment(BaseModel):
    ref: str
    page: int | None
    text: str


class DocumentMatch(BaseModel):
    topics: list[int]
    path: str
    fragment: DocumentFragment
    previous: DocumentFragment | None = None
    next: DocumentFragment | None = None
