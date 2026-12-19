from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue
from pydantic.alias_generators import to_camel

from src.courses.domain.assessment.enums import AttemptStatus


class AttemptResponse(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=to_camel,
        from_attributes=True,
    )

    id: UUID = Field(description="Системный уникальный идентификатор.")
    created_at: AwareDatetime = Field(description="Дата создания.")
    updated_at: AwareDatetime = Field(description="Дата последнего обновления.")
    assignment_id: UUID
    version_id: UUID
    member_id: UUID

    attempt: int
    status: AttemptStatus

    answers: dict[str, JsonValue]

    expires_at: AwareDatetime | None = None


class ReadAttemptBasicInfoDTO(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=to_camel,
        from_attributes=True,
    )
    id: UUID = Field(description="Системный уникальный идентификатор.")
    assignment_id: UUID
    version_id: UUID
    member_id: UUID
    course_version_id: UUID | None = None
    course_version: int | None = None


class MyAttemptHistory(ReadAttemptBasicInfoDTO):
    title: str
    attempt: int
    status: AttemptStatus
    created_at: AwareDatetime
