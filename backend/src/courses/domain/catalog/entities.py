from __future__ import annotations

from typing import Any

from dataclasses import dataclass, field
from uuid import UUID

from ddf.domain.models import AggregateRoot, Entity

from src.courses.domain.catalog.enums import (
    CourseEnrollmentMode,
    CourseVersionStatus,
    CourseVisibility,
    DifficultyLevel,
)
from src.courses.domain.enrollment.entities import Member


@dataclass(kw_only=True, slots=True)
class Lesson(Entity):
    module_id: UUID
    title: str
    description: str
    rank: str
    learning_objectives: list[str] = field(default_factory=list)
    content_blocks: list[dict[str, Any]] = field(default_factory=list)
    estimated_time_minutes: int | None = None

    def extend_content_blocks(self, content_blocks: list[dict[str, Any]]) -> None:
        self.content_blocks.extend(content_blocks)


@dataclass(kw_only=True, slots=True)
class Module(Entity):
    course_version_id: UUID
    title: str
    description: str
    rank: str
    learning_objectives: list[str] = field(default_factory=list)
    lessons: list[Lesson] = field(default_factory=list)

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
    image_id: str | None = None
    learning_objectives: list[str] = field(default_factory=list)
    course_settings: dict[str, Any] = field(default_factory=dict)
    assignment_settings: dict[str, Any] = field(default_factory=dict)
    changelog: str | None = None
    modules: list[Module] = field(default_factory=list)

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

    def extend_modules(self, modules: list[Module]) -> None:
        self.modules.extend(modules)


@dataclass(kw_only=True, slots=True)
class Course(AggregateRoot):
    creator_id: UUID
    organization_id: UUID
    visibility: CourseVisibility = CourseVisibility.PRIVATE
    enrollment_mode: CourseEnrollmentMode = CourseEnrollmentMode.OPEN
    popularity: int = 0
    published_version_id: UUID | None = None
    members: list[Member] = field(default_factory=list)

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None

    def change_visibility(self, visibility: CourseVisibility) -> None:
        self.visibility = visibility

    def change_enrollment_mode(self, mode: CourseEnrollmentMode) -> None:
        self.enrollment_mode = mode
