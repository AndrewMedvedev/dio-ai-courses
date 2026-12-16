from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic.alias_generators import to_camel

from src.courses.application.catalog.dtos.image_url import reject_temporary_signed_image_url
from src.courses.application.catalog.dtos.settings import (
    AssignmentSettingsDTO,
    AssignmentSettingsUpdateDTO,
    CourseSettingsDTO,
    CourseSettingsUpdateDTO,
)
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
    published_at: datetime | None = None


class CourseCreatedResponse(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    course_id: UUID
    version_id: UUID
    version: int
    version_status: CourseVersionStatus


class CreateCourseVersionDTO(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    _validate_image_url = field_validator("image_url")(reject_temporary_signed_image_url)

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

    @model_validator(mode="after")
    def validate_settings(self) -> CreateCourseVersionDTO:
        CourseSettingsDTO.model_validate(self.course_settings)
        AssignmentSettingsDTO.model_validate(self.assignment_settings)
        return self

    @model_validator(mode="after")
    def reject_null_for_non_nullable_metadata(self) -> CreateCourseVersionDTO:
        non_nullable_fields = {"title", "description", "difficulty", "tags", "learning_objectives"}
        invalid = [
            name
            for name in self.model_fields_set & non_nullable_fields
            if getattr(self, name) is None
        ]
        if invalid:
            raise ValueError(f"Fields cannot be null: {', '.join(sorted(invalid))}")
        return self


class UpdateCourseVersionDTO(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    _validate_image_url = field_validator("image_url")(reject_temporary_signed_image_url)

    title: str | None = None
    description: str | None = None
    difficulty: DifficultyLevel | None = None
    tags: list[str] | None = None
    image_url: str | None = None
    learning_objectives: list[str] | None = None
    course_settings: dict | None = None
    assignment_settings: dict | None = None
    changelog: str | None = None

    @model_validator(mode="after")
    def validate_settings(self) -> UpdateCourseVersionDTO:
        if self.course_settings is not None:
            CourseSettingsUpdateDTO.model_validate(self.course_settings)
        if self.assignment_settings is not None:
            AssignmentSettingsUpdateDTO.model_validate(self.assignment_settings)
        return self

    @model_validator(mode="after")
    def reject_null_for_non_nullable_fields(self) -> UpdateCourseVersionDTO:
        nullable_fields = {"image_url", "changelog"}
        invalid = [
            name for name in self.model_fields_set - nullable_fields if getattr(self, name) is None
        ]
        if invalid:
            raise ValueError(f"Fields cannot be null: {', '.join(sorted(invalid))}")
        return self
