from uuid import UUID

from ddf.application.dtos import Sort
from ddf.application.dtos.sorting import parse_sort_query_param
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from src.courses.application.catalog.dtos.version import CourseVersionResponse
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
    published_version_id: UUID | None = None


class PublicCourseFilters(BaseModel):
    model_config = ConfigDict(populate_by_name=True, alias_generator=to_camel)

    search: str | None = None
    sort: str | None = None
    tags: list[str] | None = None
    difficulty: DifficultyLevel | None = None

    @property
    def ordering(self) -> Sort:
        if not self.sort:
            return Sort(field="created_at", direction="desc")
        order = parse_sort_query_param(self.sort)
        if order.field not in {"created_at", "popularity", "title", "difficulty"}:
            raise ValueError(f"Unsupported course sort: {order.field}:{order.direction}")
        return order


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
