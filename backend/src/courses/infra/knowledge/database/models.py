from __future__ import annotations

from uuid import UUID

from ddf.infra.database.sqlalchemy.base import Base, EntityMixin
from sqlalchemy import TEXT, CheckConstraint, Computed, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.courses.domain.knowledge.enums import DocumentNodeType


class DocumentOrm(Base, EntityMixin):
    __tablename__ = "documents"

    owner_id: Mapped[UUID] = mapped_column(
        nullable=False,
    )

    document_id: Mapped[UUID] = mapped_column(nullable=False)
    depth: Mapped[int] = mapped_column(nullable=False)
    preorder: Mapped[int] = mapped_column(nullable=False)
    subtree_end: Mapped[int] = mapped_column(nullable=False)
    token_count: Mapped[int] = mapped_column(nullable=False)
    subtree_token_count: Mapped[int] = mapped_column(nullable=False)
    summary: Mapped[str | None] = mapped_column(TEXT, nullable=True)

    ref: Mapped[str] = mapped_column(String(32), unique=True)
    path: Mapped[str] = mapped_column(TEXT)
    page: Mapped[int | None]
    warning: Mapped[str | None] = mapped_column(TEXT)
    search_prefix: Mapped[str] = mapped_column(TEXT)
    purpose: Mapped[str] = mapped_column(String(32))
    priority: Mapped[int]
    is_required: Mapped[bool]

    parent_node_id: Mapped[UUID | None] = mapped_column(
        ForeignKey(
            "documents.id",
            ondelete="CASCADE",
        ),
        nullable=True,
        index=True,
    )

    node_type: Mapped[DocumentNodeType] = mapped_column(
        nullable=False,
        index=True,
    )

    # Позиция узла среди непосредственных детей одного родителя.
    position: Mapped[int] = mapped_column(
        nullable=False,
        default=0,
    )

    # Заголовок используется узлами TOC и HEADING.
    title: Mapped[str | None] = mapped_column(
        TEXT,
        nullable=True,
    )

    # Содержимое используется TEXT-узлами.
    content: Mapped[str | None] = mapped_column(
        TEXT,
        nullable=True,
    )

    search_vector: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(
            "to_tsvector('simple'::regconfig, search_prefix || coalesce(title, content, '')) || "
            "to_tsvector('russian'::regconfig, search_prefix || coalesce(title, content, ''))",
            persisted=True,
        ),
        deferred=True,
    )

    parent_node: Mapped[DocumentOrm | None] = relationship(
        "DocumentOrm",
        remote_side="DocumentOrm.id",
        back_populates="children",
        foreign_keys="[DocumentOrm.parent_node_id]",
    )

    children: Mapped[list[DocumentOrm]] = relationship(
        "DocumentOrm",
        back_populates="parent_node",
        cascade="all, delete-orphan",
        passive_deletes=True,
        foreign_keys="[DocumentOrm.parent_node_id]",
        order_by="DocumentOrm.position",
    )

    __table_args__ = (
        Index("ix_doc_search", "search_vector", postgresql_using="gin"),
        Index("ix_doc_range", "owner_id", "document_id", "preorder", unique=True),
        Index("ix_doc_outline", "owner_id", "document_id", "node_type", "depth", "preorder"),
        CheckConstraint("subtree_end >= preorder", name="ck_document_range"),
        Index(
            "ix_doc_owner_parent_position",
            "owner_id",
            "parent_node_id",
            "position",
        ),
        Index(
            "ix_doc_owner_type",
            "owner_id",
            "node_type",
        ),
        CheckConstraint(
            "position >= 0",
            name="ck_document_position_non_negative",
        ),
        CheckConstraint(
            "id != parent_node_id",
            name="ck_no_self_parent",
        ),
    )
