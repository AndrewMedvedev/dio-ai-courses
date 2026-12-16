from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator
from pydantic.alias_generators import to_camel

from src.courses.application.catalog.dtos.image_url import reject_temporary_signed_image_url
from src.courses.domain.catalog.enums import (
    CourseEnrollmentMode,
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
    archived_at: AwareDatetime | None = None
    published_version_id: UUID | None = None


class PublicCourseFilters(BaseModel):
    model_config = ConfigDict(populate_by_name=True, alias_generator=to_camel)

    search: str | None = None
    sort: str | None = None
    tags: list[str] | None = None
    difficulty: DifficultyLevel | None = None


class CourseListResponse(CourseResponse):
    title: str | None = None
    description: str | None = None
    difficulty: DifficultyLevel | None = None
    tags: list[str] = Field(default_factory=list)
    image_url: str | None = None
    learning_objectives: list[str] = Field(default_factory=list)
    version: int | None = None
    version_id: UUID | None = None
    version_status: str | None = None
    published_version_id: UUID | None = None
    published_version: int | None = None


class PublicCourseResponse(CourseResponse):
    title: str
    description: str
    difficulty: DifficultyLevel
    tags: list[str] = Field(default_factory=list)
    image_url: str | None = None
    learning_objectives: list[str] = Field(default_factory=list)
    version: int


class CreateCourseDTO(BaseModel):
    model_config = ConfigDict(populate_by_name=True, alias_generator=to_camel, extra="forbid")

    _validate_image_url = field_validator("image_url")(reject_temporary_signed_image_url)

    title: str
    description: str
    difficulty: DifficultyLevel = DifficultyLevel.BEGINNER
    tags: list[str] = Field(default_factory=list)
    image_url: str | None = None
    learning_objectives: list[str] = Field(default_factory=list)
