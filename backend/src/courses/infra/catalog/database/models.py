from __future__ import annotations

from typing import TYPE_CHECKING, Any

from datetime import datetime
from uuid import UUID

from ddf.infra.database.sqlalchemy.base import Base, EntityMixin
from sqlalchemy import (
    TEXT,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from src.courses.infra.enrollment.database.models import MemberOrm
    from src.courses.infra.learning.database.models import CourseProgressOrm


class CourseOrm(Base, EntityMixin):
    __tablename__ = "courses"
    __table_args__ = (
        ForeignKeyConstraint(
            ["id", "published_version_id"],
            ["course_versions.course_id", "course_versions.id"],
            name="fk_courses_published_version_same_course",
            use_alter=True,
        ),
    )

    popularity: Mapped[int] = mapped_column(Integer, default=0)
    creator_id: Mapped[UUID]
    organization_id: Mapped[UUID]
    visibility: Mapped[str]
    enrollment_mode: Mapped[str]
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_version_id: Mapped[UUID | None] = mapped_column(nullable=True)

    versions: Mapped[list[CourseVersionOrm]] = relationship(
        back_populates="course",
        foreign_keys="CourseVersionOrm.course_id",
        order_by="CourseVersionOrm.version",
        cascade="save-update, merge",
        passive_deletes=True,
    )
    members: Mapped[list[MemberOrm]] = relationship(back_populates="course")
    course_progress: Mapped[list[CourseProgressOrm]] = relationship(back_populates="course")


class CourseVersionOrm(Base, EntityMixin):
    __tablename__ = "course_versions"
    __table_args__ = (
        UniqueConstraint("course_id", "id", name="uq_course_versions_course_id_id"),
        UniqueConstraint("course_id", "version", name="uq_course_versions_course_version"),
        CheckConstraint("version >= 1", name="ck_course_versions_positive_version"),
        Index(
            "uq_course_versions_one_published",
            "course_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL AND status = 'published'"),
        ),
        Index(
            "uq_course_versions_one_working",
            "course_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL AND status IN ('draft', 'in_generation')"),
        ),
    )

    course_id: Mapped[UUID] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    version: Mapped[int]
    title: Mapped[str]
    description: Mapped[str] = mapped_column(TEXT)
    difficulty: Mapped[str]
    tags: Mapped[list[str]] = mapped_column(JSONB, default=list)
    image_url: Mapped[str | None] = mapped_column(nullable=True)
    learning_objectives: Mapped[list[str]] = mapped_column(JSONB, default=list)
    course_settings: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    assignment_settings: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    status: Mapped[str]
    changelog: Mapped[str | None] = mapped_column(nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    course: Mapped[CourseOrm] = relationship(
        back_populates="versions",
        foreign_keys=[course_id],
    )
    modules: Mapped[list[ModuleOrm]] = relationship(
        back_populates="course_version",
        order_by="ModuleOrm.rank",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ModuleOrm(Base, EntityMixin):
    __tablename__ = "modules"
    __table_args__ = (
        UniqueConstraint(
            "course_version_id",
            "rank",
            name="uq_module_course_version_rank",
            deferrable=True,
            initially="DEFERRED",
        ),
    )

    course_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("course_versions.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str]
    description: Mapped[str] = mapped_column(TEXT)
    rank: Mapped[str] = mapped_column(String(128, collation="C"), nullable=False)
    learning_objectives: Mapped[list[str]] = mapped_column(JSONB, default=list)

    course_version: Mapped[CourseVersionOrm] = relationship(back_populates="modules")
    lessons: Mapped[list[LessonOrm]] = relationship(
        back_populates="module",
        order_by="LessonOrm.rank",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class LessonOrm(Base, EntityMixin):
    __tablename__ = "lessons"
    __table_args__ = (
        UniqueConstraint(
            "module_id",
            "rank",
            name="uq_lesson_module_rank",
            deferrable=True,
            initially="DEFERRED",
        ),
    )

    module_id: Mapped[UUID] = mapped_column(ForeignKey("modules.id", ondelete="CASCADE"))
    title: Mapped[str]
    description: Mapped[str] = mapped_column(TEXT)
    rank: Mapped[str] = mapped_column(String(128, collation="C"), nullable=False)
    learning_objectives: Mapped[list[str]] = mapped_column(JSONB, default=list)
    estimated_time_minutes: Mapped[int | None] = mapped_column(nullable=True)
    content_blocks: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)

    module: Mapped[ModuleOrm] = relationship(back_populates="lessons")
