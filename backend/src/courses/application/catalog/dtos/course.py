from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from src.courses.application.catalog.dtos.version import CourseVersionResponse
from src.courses.domain.catalog.enums import (
    CourseEnrollmentMode,
    CourseVersionStatus,
    CourseVisibility,
    DifficultyLevel,
)


class CourseResponse(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True, alias_generator=to_camel, from_attributes=True
    )

    id: UUID
    created_at: AwareDatetime
    updated_at: AwareDatetime
    popularity: int
    creator_id: UUID
    organization_id: UUID
    visibility: CourseVisibility
    enrollment_mode: CourseEnrollmentMode
    published_version_id: UUID | None = None


class PublicCourseFilters(BaseModel):
    model_config = ConfigDict(populate_by_name=True, alias_generator=to_camel)

    search: str | None = None
    sort: str | None = None
    tags: list[str] | None = None
    difficulty: DifficultyLevel | None = None


class PublicCourseResponse(CourseResponse):
    title: str
    description: str
    difficulty: DifficultyLevel
    tags: list[str]
    image_id: str | None
    learning_objectives: list[str]
    version: int


class CourseListResponse(PublicCourseResponse):
    version_id: UUID
    version_status: CourseVersionStatus
    published_version: int | None


class CreateCourseDTO(BaseModel):
    model_config = ConfigDict(populate_by_name=True, alias_generator=to_camel, extra="forbid")

    title: str
    description: str
    difficulty: DifficultyLevel = DifficultyLevel.BEGINNER
    tags: list[str] = Field(default_factory=list)
    image_id: str | None = None
    learning_objectives: list[str] = Field(default_factory=list)


class CourseCreateResponse(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    course: CourseResponse
    version: CourseVersionResponse
