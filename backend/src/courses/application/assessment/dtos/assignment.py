from typing import Annotated, Literal

from dataclasses import dataclass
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


@dataclass(frozen=True, slots=True)
class AssignmentUnitRef:
    course_id: UUID
    unit_type: UnitType
    unit_id: UUID


@dataclass(frozen=True, slots=True)
class AssignmentRef(AssignmentUnitRef):
    assignment_id: UUID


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

    unit_type: UnitType
    unit_id: UUID
    version: int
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


class StudentTestQuestion(BaseModel):
    text: str
    options: list[str] | None = None


class StudentTestContent(BaseModel):
    type: Literal[AssignmentType.TEST]
    questions: list[StudentTestQuestion]


class StudentPracticeContent(BaseModel):
    type: Literal[AssignmentType.PRACTICE]
    instructions: str
    tasks: list[str]


class StudentAssignmentVersion(BaseModel):
    id: UUID
    version: int
    title: str
    description: str
    content: Annotated[StudentPracticeContent | StudentTestContent, Field(discriminator="type")]
