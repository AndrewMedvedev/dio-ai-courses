from __future__ import annotations

from uuid import UUID

from ddf.infra.database.sqlalchemy.base import Base, EntityMixin
from sqlalchemy import TEXT, CheckConstraint, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.courses.domain.knowledge.enums import DocumentNodeType


class DocumentOrm(Base, EntityMixin):
    __tablename__ = "documents"

    owner_id: Mapped[UUID] = mapped_column(
        nullable=False,
    )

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
