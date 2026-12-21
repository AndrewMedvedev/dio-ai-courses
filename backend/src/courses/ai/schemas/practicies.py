from __future__ import annotations

from typing import Annotated, Literal, Self

from abc import ABC

from pydantic import (
    BaseModel,
    Field,
    NonNegativeFloat,
    NonNegativeInt,
    PositiveInt,
    model_validator,
)

from src.courses.domain.assessment.enums import TestType

PASSING_TEST_SCORE = 61


class PracticeResult(BaseModel):
    score: NonNegativeFloat = Field(
        ge=0.0, le=100.0, description="Балл за работу по шкале от 0 до 100."
    )
    ai_feedback: str | None = Field(
        default=None, min_length=1, description="Разбор ответа участника или null."
    )

    @property
    def is_passed(self) -> bool:
        return self.score >= PASSING_TEST_SCORE


class DetailedAnswerQuestion(BaseModel):
    """Вопрос с развёрнутым ответом"""

    text: str = Field(pattern=r"\S", description="Сформулированный вопрос")
    excepted_answer: str = Field(
        pattern=r"\S", description="Пример правильного ответа на поставленный вопрос"
    )
    hint: str | None = Field(default=None, description="Подсказка (если нужно)")
    points: PositiveInt = Field(
        default=1, description="Количество баллов полученное за правильный ответ"
    )


class MultipleChoiceQuestion(BaseModel):
    """Вопрос с выбором вариантов ответа"""

    text: str = Field(pattern=r"\S", max_length=600, description="Сформулированный вопрос")
    options: list[Annotated[str, Field(pattern=r"\S")]] = Field(
        ..., min_length=2, description="Варианты ответа"
    )
    correct_answer: NonNegativeInt = Field(description="Индекс правильного ответа")
    points: PositiveInt = Field(
        default=1, description="Количество баллов полученное за правильный ответ"
    )

    @model_validator(mode="after")
    def check_answer_index(self) -> Self:
        if self.correct_answer >= len(self.options):
            raise ValueError("Индекс ответа выходит за границы списка вариантов")
        return self


class KnowledgeTest(ABC, BaseModel):
    """Тестирования для проверки знаний"""

    test_type: TestType = Field(description="Формат ответов на вопросы теста.")
    title: str = Field(description="Название тестирование")
    estimated_time_minutes: PositiveInt = Field(
        description="Примерное время в минутах за которое можно выполнить тестирование"
    )
    questions: list[MultipleChoiceQuestion | DetailedAnswerQuestion] = Field(
        min_length=1, description="Вопросы для проверки знаний."
    )


class MultipleChoiceTest(KnowledgeTest):
    """Тестирование с выбором варианта ответа"""

    test_type: Literal[TestType.MULTIPLE_CHOICE] = Field(
        default=TestType.MULTIPLE_CHOICE, description="Тип вопросов этого теста."
    )
    questions: list[MultipleChoiceQuestion] = Field(
        ..., min_length=10, max_length=30, description="Вопросы с выбором варианта ответа"
    )


class DetailedAnswerTest(KnowledgeTest):
    """Тестирование с развёрнутым вариантом ответа"""

    test_type: Literal[TestType.DETAILED_ANSWER] = Field(
        default=TestType.DETAILED_ANSWER, description="Тип вопросов этого теста."
    )
    questions: list[DetailedAnswerQuestion] = Field(
        ..., min_length=5, max_length=15, description="Вопросы с развёрнутым ответом"
    )


AnyKnowledgeTest = DetailedAnswerTest | MultipleChoiceTest
