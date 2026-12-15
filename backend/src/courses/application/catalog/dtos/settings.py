from typing import Self

from pydantic import BaseModel, ConfigDict, StrictBool, model_validator
from pydantic.alias_generators import to_camel
from pydantic.fields import Field
from pydantic.json_schema import SkipJsonSchema

from src.courses.application.catalog.enums import (
    AssignmentPolicy,
    CourseCompletionPolicy,
    NavigationPolicy,
)
from src.courses.domain.catalog.enums import CourseEnrollmentMode, CourseVisibility


class CourseAvailabilityDTO(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True, alias_generator=to_camel, from_attributes=True
    )

    visibility: CourseVisibility
    enrollment_mode: CourseEnrollmentMode


class CourseAvailabilityUpdateDTO(BaseModel):
    model_config = ConfigDict(populate_by_name=True, alias_generator=to_camel)

    visibility: CourseVisibility | None = None
    enrollment_mode: CourseEnrollmentMode | None = None


class CourseSettingsDTO(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=to_camel,
        from_attributes=True,
    )
    navigation_policy: NavigationPolicy = NavigationPolicy.FREE
    completion_policy: CourseCompletionPolicy = CourseCompletionPolicy.ALL_LESSONS
    mentor_enabled: StrictBool = True


class AssignmentSettingsDTO(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=to_camel,
        from_attributes=True,
    )
    creation_policy: AssignmentPolicy = AssignmentPolicy.TEACHER_ONLY
    evaluation_policy: AssignmentPolicy = AssignmentPolicy.TEACHER_ONLY
    auto_generate_missing: StrictBool = False
    practice_enabled: StrictBool = True
    tests_enabled: StrictBool = True
    pool_size: int = Field(default=1, ge=0)


class SettingsUpdateDTO(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=to_camel,
        from_attributes=True,
    )

    @model_validator(mode="after")
    def reject_explicit_null(self) -> Self:
        if any(getattr(self, name) is None for name in self.model_fields_set):
            raise ValueError("Explicit null is not allowed in course settings")
        return self


class CourseSettingsUpdateDTO(SettingsUpdateDTO):
    navigation_policy: NavigationPolicy | SkipJsonSchema[None] = None
    completion_policy: CourseCompletionPolicy | SkipJsonSchema[None] = None
    mentor_enabled: StrictBool | SkipJsonSchema[None] = None


class AssignmentSettingsUpdateDTO(SettingsUpdateDTO):
    creation_policy: AssignmentPolicy | SkipJsonSchema[None] = None
    evaluation_policy: AssignmentPolicy | SkipJsonSchema[None] = None
    auto_generate_missing: StrictBool | SkipJsonSchema[None] = None
    practice_enabled: StrictBool | SkipJsonSchema[None] = None
    tests_enabled: StrictBool | SkipJsonSchema[None] = None
