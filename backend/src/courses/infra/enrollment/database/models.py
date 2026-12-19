from __future__ import annotations

from typing import TYPE_CHECKING

from datetime import datetime
from uuid import UUID

from ddf.infra.database.sqlalchemy.base import Base, EntityMixin
from sqlalchemy import TEXT, DateTime, ForeignKey, ForeignKeyConstraint, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from src.courses.infra.catalog.database.models import CourseOrm


class MemberOrm(Base, EntityMixin):
    __tablename__ = "members"

    course_id: Mapped[UUID] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    course_version_id: Mapped[UUID | None] = mapped_column(nullable=True)
    role: Mapped[str] = mapped_column(TEXT)

    user_id: Mapped[UUID]

    course: Mapped[CourseOrm] = relationship(back_populates="members")

    __table_args__ = (
        ForeignKeyConstraint(
            ["course_id", "course_version_id"],
            ["course_versions.course_id", "course_versions.id"],
            name="fk_members_course_version_same_course",
        ),
        UniqueConstraint("course_id", "user_id", name="uq_member"),
        Index("ix_members_user_id", "user_id"),
    )


class InvitationOrm(Base, EntityMixin):
    __tablename__ = "course_invitations"

    title: Mapped[str]
    course_id: Mapped[UUID]
    user_id: Mapped[UUID | None] = mapped_column(nullable=True)
    email: Mapped[str]
    token: Mapped[str] = mapped_column(unique=True)
    invited_by: Mapped[UUID]
    role: Mapped[str]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_used: Mapped[bool]

    __table_args__ = (
        Index("ix_course_invitation_email", "email"),
        Index("ix_course_invitation_expires_at", "expires_at"),
    )
