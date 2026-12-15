from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from src.courses.domain.catalog.enums import CourseVersionStatus, DifficultyLevel


class CourseVersionResponse(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel, populate_by_name=True, from_attributes=True
    )

    id: UUID
    course_id: UUID
    version: int
    title: str
    description: str
    difficulty: DifficultyLevel
    tags: list[str]
    image_url: str | None = None
    learning_objectives: list[str] = Field(default_factory=list)
    course_settings: dict
    assignment_settings: dict
    status: CourseVersionStatus
    changelog: str | None = None
    published_at: str | None = None


class CourseCreatedResponse(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    course_id: UUID
    version_id: UUID
    version: int
    version_status: CourseVersionStatus


class CreateCourseVersionDTO(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    source_version_id: UUID | None = None
    title: str | None = None
    description: str | None = None
    difficulty: DifficultyLevel | None = None
    tags: list[str] | None = None
    image_url: str | None = None
    learning_objectives: list[str] = Field(default_factory=list)
    course_settings: dict = Field(default_factory=dict)
    assignment_settings: dict = Field(default_factory=dict)
    copy_modules: bool = True
    copy_lessons: bool = True
    copy_content: bool = True
    copy_assignments: bool = True
    copy_settings: bool = True
    changelog: str | None = None


class UpdateCourseVersionDTO(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    title: str | None = None
    description: str | None = None
    difficulty: DifficultyLevel | None = None
    tags: list[str] | None = None
    image_url: str | None = None
    learning_objectives: list[str] | None = None
    course_settings: dict | None = None
    assignment_settings: dict | None = None
    changelog: str | None = None
