from typing import Annotated, Literal, Self

from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    PositiveInt,
    model_validator,
)
from pydantic.alias_generators import to_camel

from src.courses.domain.assessment.enums import AssignmentType, TestType


class AssessmentContentDTO(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=to_camel,
        from_attributes=True,
    )


class PracticeContent(AssessmentContentDTO):
    type: Literal[AssignmentType.PRACTICE] = Field(
        description="Практическое задание с загрузкой файла."
    )
    instructions: str = Field(description="Постановка практической задачи и ожидаемый результат.")
    tasks: list[Annotated[str, Field(pattern=r"\S")]] = Field(
        min_length=1, description="Что участник должен выполнить по шагам."
    )
    evaluation_criteria: list[str] = Field(
        description="Проверяемые критерии оценки выполненной работы."
    )
    submission_instructions: str = Field(
        min_length=1, description="Как подготовить и сдать файл работы."
    )
    allowed_extensions: list[str] = Field(
        default_factory=lambda: ["*"],
        description="Допустимые расширения файла или * для любого формата.",
        min_length=1,
    )


class TestQuestionBase(AssessmentContentDTO):
    text: str = Field(
        min_length=1, description="Вопрос участнику без подсказки правильного ответа."
    )


class MultipleChoiceQuestion(TestQuestionBase):
    options: list[str] = Field(
        min_length=2, description="Различные варианты ответа, из которых ровно один верный."
    )
    correct_answer: int = Field(
        ge=0, strict=True, description="Индекс верного варианта, начиная с нуля."
    )

    @model_validator(mode="after")
    def check_answer_index(self) -> Self:
        if self.correct_answer >= len(self.options):
            raise ValueError("Correct answer must reference an existing option")
        return self


class DetailedAnswerQuestion(TestQuestionBase):
    expected_answer: str = Field(
        min_length=1, description="Эталонный ответ с необходимыми аргументами."
    )


class MultipleChoiceTestContent(AssessmentContentDTO):
    type: Literal[AssignmentType.TEST] = Field(description="Тест для проверки знаний.")
    test_type: Literal[TestType.MULTIPLE_CHOICE] = Field(
        description="Формат ответов на вопросы теста."
    )
    questions: list[MultipleChoiceQuestion] = Field(
        min_length=1, description="Вопросы для проверки заданной темы."
    )


class DetailedAnswerTestContent(AssessmentContentDTO):
    model_config = ConfigDict(extra="forbid")

    type: Literal[AssignmentType.TEST] = Field(description="Тест для проверки знаний.")
    test_type: Literal[TestType.DETAILED_ANSWER] = Field(
        description="Формат ответов на вопросы теста."
    )
    questions: list[DetailedAnswerQuestion] = Field(
        min_length=1, description="Вопросы для проверки заданной темы."
    )


CreateTestContent = Annotated[
    MultipleChoiceTestContent | DetailedAnswerTestContent,
    Field(discriminator="test_type"),
]

CreateAssignmentContent = PracticeContent | CreateTestContent


class MemberTestQuestion(AssessmentContentDTO):
    """Вопрос для участника, без правильного или эталонного ответа."""

    text: str
    options: list[str] | None = Field(default=None, min_length=2)


class TestQuestion(MemberTestQuestion):
    correct_answer: int | None = Field(default=None, ge=0)
    expected_answer: str | None = None

    @model_validator(mode="after")
    def check_answer_index(self) -> Self:
        if self.correct_answer is not None and (
            self.options is None or self.correct_answer >= len(self.options)
        ):
            raise ValueError("Correct answer must reference an existing option")
        return self


class TestContent(AssessmentContentDTO):
    """Тест с ключами ответов. У ранее сохранённой версии подтип может отсутствовать."""

    type: Literal[AssignmentType.TEST]
    test_type: TestType | None = None
    questions: list[TestQuestion] = Field(min_length=1)


class MemberTestContent(AssessmentContentDTO):
    type: Literal[AssignmentType.TEST]
    test_type: TestType | None = None
    questions: list[MemberTestQuestion] = Field(min_length=1)


class VersionRules(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=to_camel,
        from_attributes=True,
    )

    available_from: AwareDatetime | None = Field(
        default=None,
        description="Дата и время, начиная с которых можно начать новую попытку. "
        "Если не указаны, ограничений на время начала нет.",
    )
    due_at: AwareDatetime | None = Field(
        default=None,
        description="Общий срок сдачи задания. С этого момента нельзя начать "
        "новую попытку или сдать начатую. Если не указан, общего срока сдачи нет.",
    )
    time_limit_seconds: PositiveInt | None = Field(
        default=None,
        description="Лимит времени на одну попытку в секундах с момента её начала. "
        "Если не указан, индивидуального лимита времени нет.",
    )
    max_attempts: int | None = Field(
        default=None,
        ge=0,
        description="Максимальное число попыток участника по этой версии задания. "
        "Ноль запрещает начинать попытки; если лимит не указан, число попыток не ограничено.",
    )
    required: bool = Field(
        description="Считается ли задание обязательным при расчёте завершения курса "
        "по обязательным заданиям.",
    )
    max_score: int = Field(
        gt=0,
        description="Максимальный балл, который можно получить за выполнение задания.",
    )
    min_score: int = Field(
        ge=0,
        description="Минимальный балл для успешного выполнения задания.",
    )

    @model_validator(mode="after")
    def validate_availability_window(self) -> Self:

        if (
            self.available_from is not None
            and self.due_at is not None
            and self.available_from >= self.due_at
        ):
            raise ValueError("availableFrom must be earlier than dueAt")

        return self


class MemberVersionRules(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=to_camel,
        from_attributes=True,
    )

    available_from: AwareDatetime | None = None
    due_at: AwareDatetime | None = None
    time_limit_seconds: PositiveInt | None = None
    max_attempts: int | None = Field(default=None, ge=0)


class VersionResponseBase(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=to_camel,
        from_attributes=True,
    )

    id: UUID = Field(description="Системный уникальный идентификатор.")
    created_at: AwareDatetime = Field(description="Дата создания.")
    updated_at: AwareDatetime = Field(description="Дата последнего обновления.")

    assignment_id: UUID
    version: int
    title: str
    description: str
    rules: VersionRules


class VersionResponse(VersionResponseBase):
    content: Annotated[
        PracticeContent | TestContent,
        Field(discriminator="type"),
    ]


class MemberVersionResponse(VersionResponseBase):
    rules: MemberVersionRules
    content: Annotated[
        PracticeContent | MemberTestContent,
        Field(discriminator="type"),
    ]


class StartAttemptResponse(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=to_camel,
        from_attributes=True,
    )

    version: MemberVersionResponse
    attempt_id: UUID
