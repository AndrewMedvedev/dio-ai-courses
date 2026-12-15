from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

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


class CreateCourseDTO(BaseModel):
    model_config = ConfigDict(populate_by_name=True, alias_generator=to_camel)

    title: str
    description: str
    difficulty: DifficultyLevel = DifficultyLevel.BEGINNER
    tags: list[str] = Field(default_factory=list)
    image_url: str | None = None
    learning_objectives: list[str] = Field(default_factory=list)
