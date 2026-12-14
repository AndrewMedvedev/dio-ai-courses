from __future__ import annotations

from typing import TYPE_CHECKING

from datetime import datetime
from uuid import UUID

from ddf.infra.database.sqlalchemy.base import Base, EntityMixin
from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from src.courses.infra.catalog.database.models import CourseOrm


class LessonTheorySessionOrm(Base, EntityMixin):
    __tablename__ = "lesson_theory_sessions"

    __table_args__ = (
        Index(
            "ix_lesson_theory_sessions_lesson_member_created_at_id",
            "lesson_id",
            "member_id",
            "created_at",
        ),
        CheckConstraint(
            "active_time_seconds >= 0",
            name="ck_lesson_theory_session_active_time_non_negative",
        ),
        CheckConstraint(
            "max_scroll_depth_percent BETWEEN 0 AND 100",
            name="ck_lesson_theory_session_scroll_depth_range",
        ),
    )

    lesson_id: Mapped[UUID] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"),
        nullable=False,
    )
    member_id: Mapped[UUID]
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    active_time_seconds: Mapped[int] = mapped_column(default=0)
    max_scroll_depth_percent: Mapped[int] = mapped_column(default=0)


class CourseProgressOrm(Base, EntityMixin):
    __tablename__ = "course_progress"

    member_id: Mapped[UUID]
    progress_percent: Mapped[float] = mapped_column(Float, default=0)
    course_id: Mapped[UUID] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"),
        nullable=False,
    )
    module_progresses: Mapped[list[ModuleProgressOrm]] = relationship(
        back_populates="course_progress",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    course: Mapped[CourseOrm] = relationship(
        back_populates="course_progress",
    )

    __table_args__ = (
        UniqueConstraint("member_id", "course_id", name="uq_course_progress_member_course"),
        Index(
            "ix_course_progress_course_created_at_id",
            "course_id",
            "created_at",
        ),
    )


class ModuleProgressOrm(Base, EntityMixin):
    __tablename__ = "module_progress"

    course_progress_id: Mapped[UUID] = mapped_column(
        ForeignKey("course_progress.id", ondelete="CASCADE"),
        nullable=False,
    )
    module_id: Mapped[UUID]
    course_progress: Mapped[CourseProgressOrm] = relationship(back_populates="module_progresses")
    lesson_progresses: Mapped[list[LessonProgressOrm]] = relationship(
        back_populates="module_progress",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (
        UniqueConstraint(
            "course_progress_id",
            "module_id",
            name="uq_module_progress_course_module",
        ),
        Index("ix_module_progress_course_progress_id", "course_progress_id"),
    )


class LessonProgressOrm(Base, EntityMixin):
    __tablename__ = "lesson_progress"

    module_progress_id: Mapped[UUID] = mapped_column(
        ForeignKey("module_progress.id", ondelete="CASCADE"),
        nullable=False,
    )
    lesson_id: Mapped[UUID]
    theory_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=None,
    )
    practice_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=None,
    )
    test_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=None,
    )
    module_progress: Mapped[ModuleProgressOrm] = relationship(back_populates="lesson_progresses")
    __table_args__ = (
        UniqueConstraint(
            "module_progress_id",
            "lesson_id",
            name="uq_lesson_progress_module_lesson",
        ),
    )
