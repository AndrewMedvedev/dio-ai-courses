from typing import Self

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel
from pydantic.json_schema import SkipJsonSchema

from src.courses.domain.catalog.enums import CourseVersionStatus, DifficultyLevel


class CourseVersionResponse(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )

    id: UUID
    course_id: UUID
    version: int
    title: str
    description: str
    difficulty: DifficultyLevel
    tags: list[str]
    image_id: str | None = None
    learning_objectives: list[str] = Field(default_factory=list)
    course_settings: dict
    assignment_settings: dict
    status: CourseVersionStatus
    changelog: str | None = None


class CreateNewVersionDTO(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=to_camel,
        extra="forbid",
    )

    source_version_id: UUID
    copy_assessments: bool = True
    changelog: str | None = None


class UpdateCourseVersionDTO(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=to_camel,
        extra="forbid",
    )
    title: str | SkipJsonSchema[None] = None
    description: str | SkipJsonSchema[None] = None
    difficulty: DifficultyLevel | SkipJsonSchema[None] = None
    tags: list[str] | SkipJsonSchema[None] = None
    image_id: str | None = None
    learning_objectives: list[str] | SkipJsonSchema[None] = None
    changelog: str | None = None

    @model_validator(mode="after")
    def reject_explicit_null(self) -> Self:
        for field in self.model_fields_set - {"image_id", "changelog"}:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self
