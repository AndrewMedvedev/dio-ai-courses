from __future__ import annotations

from typing import TYPE_CHECKING, Any

from uuid import UUID

from ddf.infra.database.sqlalchemy.base import Base, EntityMixin
from sqlalchemy import TEXT, Enum, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.courses.domain.catalog.enums import CourseStatus, DifficultyLevel

if TYPE_CHECKING:
    from src.courses.infra.enrollment.database.models import MemberOrm
    from src.courses.infra.learning.database.models import CourseProgressOrm


class CourseOrm(Base, EntityMixin):
    __tablename__ = "courses"

    title: Mapped[str]
    description: Mapped[str]
    difficulty: Mapped[DifficultyLevel] = mapped_column(Enum(DifficultyLevel))
    tags: Mapped[list[str]] = mapped_column(JSONB, default=list)
    status: Mapped[CourseStatus] = mapped_column(Enum(CourseStatus))
    version: Mapped[int]
    popularity: Mapped[int] = mapped_column(Integer, default=0)
    creator_id: Mapped[UUID]
    organization_id: Mapped[UUID]
    image_url: Mapped[str | None] = mapped_column(nullable=True)
    learning_objectives: Mapped[list[str]] = mapped_column(JSONB, default=list)

    modules: Mapped[list[ModuleOrm]] = relationship(
        back_populates="course",
        order_by="ModuleOrm.rank",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    members: Mapped[list[MemberOrm]] = relationship(back_populates="course")
    course_settings: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    assignment_settings: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)

    course_progress: Mapped[list[CourseProgressOrm]] = relationship(back_populates="course")


class ModuleOrm(Base, EntityMixin):
    __tablename__ = "modules"

    course_id: Mapped[UUID] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    title: Mapped[str]
    description: Mapped[str] = mapped_column(TEXT)
    rank: Mapped[str] = mapped_column(
        String(128, collation="C"),
        nullable=False,
    )

    learning_objectives: Mapped[list[str]] = mapped_column(JSONB, default=list)

    course: Mapped[CourseOrm] = relationship(back_populates="modules")
    lessons: Mapped[list[LessonOrm]] = relationship(
        back_populates="module",
        order_by="LessonOrm.rank",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (
        UniqueConstraint(
            "course_id",
            "rank",
            name="uq_module_course_rank",
            deferrable=True,
            initially="DEFERRED",
        ),
    )


class LessonOrm(Base, EntityMixin):
    __tablename__ = "lessons"

    module_id: Mapped[UUID] = mapped_column(
        ForeignKey("modules.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str]
    description: Mapped[str] = mapped_column(TEXT)
    rank: Mapped[str] = mapped_column(
        String(128, collation="C"),
        nullable=False,
    )
    learning_objectives: Mapped[list[str]] = mapped_column(
        JSONB,
        default=list,
    )
    estimated_time_minutes: Mapped[int | None] = mapped_column(
        nullable=True,
    )
    content_blocks: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)

    module: Mapped[ModuleOrm] = relationship(
        back_populates="lessons",
    )

    __table_args__ = (
        UniqueConstraint(
            "module_id",
            "rank",
            name="uq_lesson_module_rank",
            deferrable=True,
            initially="DEFERRED",
        ),
    )
