from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from .basic import BasicInfoDTO
from .position import RelativePosition


class ModuleResponse(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True, alias_generator=to_camel, from_attributes=True
    )

    id: UUID
    created_at: AwareDatetime
    updated_at: AwareDatetime
    course_version_id: UUID
    title: str
    description: str
    rank: str
    learning_objectives: list[str]
    lessons: list[BasicInfoDTO] = Field(default_factory=list)


class CreateModuleDTO(BaseModel):
    model_config = ConfigDict(populate_by_name=True, alias_generator=to_camel)

    title: str
    description: str
    learning_objectives: list[str] = Field(default_factory=list)
    position: RelativePosition = Field(default_factory=RelativePosition)


class CopyModuleDTO(BaseModel):
    model_config = ConfigDict(populate_by_name=True, alias_generator=to_camel, extra="forbid")

    source_module_id: UUID
    copy_lessons: bool = True
    copy_content: bool = True
    copy_assignments: bool = True
    position: RelativePosition = Field(default_factory=RelativePosition)


class MoveModuleDTO(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=to_camel,
        from_attributes=True,
    )
    course_version_id: UUID
    position: RelativePosition = Field(
        default_factory=RelativePosition,
    )


class UpdateModuleDTO(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=to_camel,
        extra="forbid",
    )

    title: str | None = None
    description: str | None = None
    learning_objectives: list[str] | None = None
