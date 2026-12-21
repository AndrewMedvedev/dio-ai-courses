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
    type: Literal[AssignmentType.PRACTICE] = Field(
        description="Формат задания или ответа участника."
    )
    stored_object_id: UUID = Field(description="Файл с выполненной практической работой.")


class ChoiceAnswer(AnswerDTO):
    question_index: int = Field(ge=0, strict=True, description="Индекс вопроса с нуля.")
    option_index: int = Field(ge=0, strict=True, description="Индекс выбранного варианта с нуля.")


class MultipleChoiceAnswer(AnswerDTO):
    type: Literal[AssignmentType.TEST] = Field(description="Формат задания или ответа участника.")
    test_type: Literal[TestType.MULTIPLE_CHOICE] = Field(
        description="Формат задания или ответа участника."
    )
    responses: list[ChoiceAnswer] = Field(description="Ответы с привязкой к номерам вопросов.")


class TextAnswer(AnswerDTO):
    question_index: int = Field(ge=0, strict=True, description="Индекс вопроса с нуля.")
    text: str = Field(min_length=1, max_length=20_000, description="Текст ответа участника.")


class DetailedAnswerAnswer(AnswerDTO):
    type: Literal[AssignmentType.TEST] = Field(description="Формат задания или ответа участника.")
    test_type: Literal[TestType.DETAILED_ANSWER] = Field(
        description="Формат задания или ответа участника."
    )
    responses: list[TextAnswer] = Field(description="Ответы с привязкой к номерам вопросов.")


TestAnswers = Annotated[
    MultipleChoiceAnswer | DetailedAnswerAnswer,
    Field(discriminator="test_type"),
]

SubmitAnswers = Annotated[
    FilePracticeAnswer | TestAnswers,
    Field(discriminator="type"),
]
