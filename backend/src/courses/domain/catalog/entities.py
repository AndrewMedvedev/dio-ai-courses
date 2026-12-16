from __future__ import annotations

from typing import Any, cast

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from ddf.domain.models import AggregateRoot, Entity

from src.courses.domain.catalog.enums import (
    CourseEnrollmentMode,
    CourseVersionStatus,
    CourseVisibility,
    DifficultyLevel,
)
from src.courses.domain.enrollment.entities import Member

_UNSET = object()


@dataclass(kw_only=True, slots=True)
class Lesson(Entity):
    module_id: UUID
    title: str
    description: str
    rank: str
    learning_objectives: list[str] = field(default_factory=list)
    content_blocks: list[dict[str, Any]] = field(default_factory=list)
    estimated_time_minutes: int | None = None

    def edit(
        self,
        *,
        title: str | None = None,
        description: str | None = None,
        learning_objectives: list[str] | None = None,
        estimated_time_minutes: int | None = None,
        content_blocks: list[dict[str, Any]] | None = None,
    ) -> None:
        if title is not None:
            self.title = title
        if description is not None:
            self.description = description
        if learning_objectives is not None:
            self.learning_objectives = list(learning_objectives)
        if estimated_time_minutes is not None:
            self.estimated_time_minutes = estimated_time_minutes
        if content_blocks is not None:
            self.content_blocks = list(content_blocks)

    def append_content_block(self, content_block: dict[str, Any]) -> None:
        self.content_blocks.append(content_block)


@dataclass(kw_only=True, slots=True)
class Module(Entity):
    course_version_id: UUID
    title: str
    description: str
    rank: str
    learning_objectives: list[str] = field(default_factory=list)
    lessons: list[Lesson] = field(default_factory=list)

    def edit(
        self,
        *,
        title: str | None = None,
        description: str | None = None,
        learning_objectives: list[str] | None = None,
    ) -> None:
        if title is not None:
            self.title = title
        if description is not None:
            self.description = description
        if learning_objectives is not None:
            self.learning_objectives = list(learning_objectives)

    def append_lesson(self, lesson: Lesson) -> None:
        self.lessons.append(lesson)

    def extend_lessons(self, lessons: list[Lesson]) -> None:
        self.lessons.extend(lessons)


@dataclass(kw_only=True, slots=True)
class CourseVersion(Entity):
    course_id: UUID
    version: int
    title: str
    description: str
    difficulty: DifficultyLevel
    tags: list[str]
    status: CourseVersionStatus = CourseVersionStatus.DRAFT
    image_url: str | None = None
    learning_objectives: list[str] = field(default_factory=list)
    course_settings: dict[str, Any] = field(default_factory=dict)
    assignment_settings: dict[str, Any] = field(default_factory=dict)
    changelog: str | None = None
    published_at: datetime | None = None
    modules: list[Module] = field(default_factory=list)

    def edit(
        self,
        *,
        title: str | None = None,
        description: str | None = None,
        difficulty: DifficultyLevel | None = None,
        tags: list[str] | None = None,
        image_url: str | object | None = _UNSET,
        learning_objectives: list[str] | None = None,
        course_settings: dict[str, Any] | None = None,
        assignment_settings: dict[str, Any] | None = None,
        changelog: str | object | None = _UNSET,
    ) -> None:
        if self.status != CourseVersionStatus.DRAFT:
            raise ValueError("Only draft course versions can be edited")
        if title is not None:
            self.title = title
        if description is not None:
            self.description = description
        if difficulty is not None:
            self.difficulty = difficulty
        if tags is not None:
            self.tags = list(tags)
        if image_url is not _UNSET:
            self.image_url = cast(str | None, image_url)
        if learning_objectives is not None:
            self.learning_objectives = list(learning_objectives)
        if course_settings is not None:
            self.course_settings = dict(course_settings)
        if assignment_settings is not None:
            self.assignment_settings = dict(assignment_settings)
        if changelog is not _UNSET:
            self.changelog = cast(str | None, changelog)

    def change_status(self, status: CourseVersionStatus) -> None:
        allowed = {
            CourseVersionStatus.DRAFT: {CourseVersionStatus.PUBLISHED},
            CourseVersionStatus.PUBLISHED: {CourseVersionStatus.ARCHIVED},
            CourseVersionStatus.IN_GENERATION: {CourseVersionStatus.DRAFT},
            CourseVersionStatus.ARCHIVED: set(),
        }
        if status not in allowed[self.status]:
            raise ValueError(f"Invalid course version transition: {self.status} -> {status}")
        self.status = status


@dataclass(kw_only=True, slots=True)
class Course(AggregateRoot):
    creator_id: UUID
    organization_id: UUID
    visibility: CourseVisibility = CourseVisibility.PRIVATE
    enrollment_mode: CourseEnrollmentMode = CourseEnrollmentMode.OPEN
    popularity: int = 0
    published_version_id: UUID | None = None
    archived_at: datetime | None = None
    members: list[Member] = field(default_factory=list)

    @property
    def is_archived(self) -> bool:
        return self.archived_at is not None

    def change_visibility(self, visibility: CourseVisibility) -> None:
        self.visibility = visibility

    def change_enrollment_mode(self, mode: CourseEnrollmentMode) -> None:
        self.enrollment_mode = mode

    def archive(self, at: datetime) -> None:
        if self.archived_at is None:
            self.archived_at = at
