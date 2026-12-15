from __future__ import annotations

from typing import Any

from datetime import datetime
from uuid import UUID

from ddf.infra.database.sqlalchemy.base import Base, EntityMixin
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
    and_,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, foreign, mapped_column, relationship


class AssignmentOrm(Base, EntityMixin):
    __tablename__ = "assignments"

    __table_args__ = (
        Index(
            "ix_assignments_unit_type_status",
            "unit_id",
            "unit_type",
            "type",
            "status",
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    course_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("course_versions.id", ondelete="CASCADE"),
        nullable=False,
    )
    type: Mapped[str]
    source: Mapped[str]
    status: Mapped[str]

    unit_type: Mapped[str]
    unit_id: Mapped[UUID]

    versions: Mapped[list[AssignmentVersionOrm]] = relationship(
        back_populates="assignment",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    attempts: Mapped[list[AssignmentAttemptOrm]] = relationship(
        back_populates="assignment",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class AssignmentVersionOrm(Base, EntityMixin):
    __tablename__ = "assignment_versions"

    __table_args__ = (
        UniqueConstraint(
            "assignment_id",
            "version",
            name="uq_assignment_versions_assignment_version",
        ),
        UniqueConstraint(
            "assignment_id",
            "id",
            name="uq_assignment_versions_assignment_id_id",
        ),
        CheckConstraint(
            "version >= 1",
            name="ck_assignment_versions_positive_version",
        ),
    )

    assignment_id: Mapped[UUID] = mapped_column(ForeignKey("assignments.id", ondelete="CASCADE"))

    version: Mapped[int]

    title: Mapped[str]
    description: Mapped[str]

    content: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=dict,
    )

    rules: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=dict,
    )

    assignment: Mapped[AssignmentOrm] = relationship(
        back_populates="versions",
    )

    attempts: Mapped[list[AssignmentAttemptOrm]] = relationship(
        back_populates="version",
        primaryjoin=lambda: and_(
            AssignmentVersionOrm.id == foreign(AssignmentAttemptOrm.version_id),
            AssignmentVersionOrm.assignment_id == AssignmentAttemptOrm.assignment_id,
        ),
        passive_deletes="all",
    )


class AssignmentAttemptOrm(Base, EntityMixin):
    __tablename__ = "assignment_attempts"

    __table_args__ = (
        ForeignKeyConstraint(
            ["assignment_id", "version_id"],
            [
                "assignment_versions.assignment_id",
                "assignment_versions.id",
            ],
            name="fk_assignment_attempts_assignment_version",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "member_id",
            "version_id",
            "attempt",
            name="uq_assignment_attempts_member_version_attempt",
        ),
        CheckConstraint(
            "attempt >= 1",
            name="ck_assignment_attempts_positive_attempt",
        ),
        Index(
            "ix_assignment_attempts_member_created_at",
            "member_id",
            text("created_at DESC"),
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    assignment_id: Mapped[UUID] = mapped_column(
        ForeignKey("assignments.id", ondelete="CASCADE"),
        index=True,
    )

    version_id: Mapped[UUID] = mapped_column(index=True)

    member_id: Mapped[UUID]

    attempt: Mapped[int]
    status: Mapped[str]

    answers: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=dict,
    )

    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    assignment: Mapped[AssignmentOrm] = relationship(
        back_populates="attempts",
    )

    version: Mapped[AssignmentVersionOrm] = relationship(
        back_populates="attempts",
        primaryjoin=lambda: and_(
            AssignmentVersionOrm.id == foreign(AssignmentAttemptOrm.version_id),
            AssignmentVersionOrm.assignment_id == AssignmentAttemptOrm.assignment_id,
        ),
    )

    evaluations: Mapped[list[AssignmentEvaluationOrm]] = relationship(
        back_populates="attempt",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class AssignmentEvaluationOrm(Base, EntityMixin):
    __tablename__ = "assignment_evaluations"

    __table_args__ = (
        CheckConstraint(
            "score >= 0 AND score < 'Infinity'::double precision",
            name="ck_assignment_evaluations_valid_score",
        ),
        Index(
            "ix_assignment_evaluations_status_created_at",
            "status",
            "created_at",
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    attempt_id: Mapped[UUID] = mapped_column(
        ForeignKey("assignment_attempts.id", ondelete="CASCADE"),
        index=True,
    )
    attempt: Mapped[AssignmentAttemptOrm] = relationship(
        back_populates="evaluations",
    )
    examiner_type: Mapped[str]
    examiner_id: Mapped[UUID | None]

    status: Mapped[str]
    result: Mapped[str]
    score: Mapped[float]
    feedback: Mapped[str]
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
    )
