from typing import Annotated, Literal

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from src.courses.domain.assessment.enums import AssignmentType, TestType


class AnswerDTO(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        alias_generator=to_camel,
        populate_by_name=True,
    )


class FilePracticeAnswer(AnswerDTO):
    type: Literal[AssignmentType.PRACTICE]
    stored_object_id: UUID


class ChoiceAnswer(AnswerDTO):
    question_index: int = Field(ge=0, strict=True)
    option_index: int = Field(ge=0, strict=True)


class MultipleChoiceAnswer(AnswerDTO):
    type: Literal[AssignmentType.TEST]
    test_type: Literal[TestType.MULTIPLE_CHOICE]
    responses: list[ChoiceAnswer]


class TextAnswer(AnswerDTO):
    question_index: int = Field(ge=0, strict=True)
    text: str = Field(min_length=1, max_length=20_000)


class DetailedAnswerAnswer(AnswerDTO):
    type: Literal[AssignmentType.TEST]
    test_type: Literal[TestType.DETAILED_ANSWER]
    responses: list[TextAnswer]


TestAnswers = Annotated[
    MultipleChoiceAnswer | DetailedAnswerAnswer,
    Field(discriminator="test_type"),
]

SubmitAnswers = Annotated[
    FilePracticeAnswer | TestAnswers,
    Field(discriminator="type"),
]
