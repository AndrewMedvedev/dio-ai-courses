from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from src.courses.application.assessment.dtos.version import (
    CreateAssignmentContent,
    VersionResponse,
    VersionRules,
)
from src.courses.domain.assessment.enums import (
    AssignmentSource,
    AssignmentStatus,
    AssignmentType,
    UnitType,
)


class AssignmentResponse(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=to_camel,
        from_attributes=True,
    )
    id: UUID = Field(description="Системный уникальный идентификатор.")
    created_at: AwareDatetime = Field(description="Дата создания.")
    updated_at: AwareDatetime = Field(description="Дата последнего обновления.")

    type: AssignmentType
    source: AssignmentSource
    status: AssignmentStatus

    unit_type: UnitType
    unit_id: UUID


class CreateAssignmentDTO(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=to_camel,
        from_attributes=True,
    )

    type: AssignmentType
    title: str
    description: str

    content: CreateAssignmentContent
    rules: VersionRules


class CreateAssignmentRevisionDTO(BaseModel):
    model_config = ConfigDict(populate_by_name=True, alias_generator=to_camel)

    title: str
    description: str
    content: CreateAssignmentContent
    rules: VersionRules


class CreateAssignmentVersionResponse(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=to_camel,
        from_attributes=True,
    )
    assignment: AssignmentResponse
    version: VersionResponse
