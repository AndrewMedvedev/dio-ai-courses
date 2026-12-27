from typing import Annotated

from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    FiniteFloat,
)
from pydantic.alias_generators import to_camel

from src.courses.application.assessment.dtos.answer import SubmitAnswers
from src.courses.application.assessment.dtos.version import CreateAssignmentContent, VersionRules
from src.courses.domain.assessment.enums import EvaluationResult, EvaluationStatus, ExaminerType


class EvaluationResponse(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=to_camel,
        from_attributes=True,
    )

    id: UUID
    examiner_type: ExaminerType
    examiner_id: UUID | None
    can_edit: bool
    status: EvaluationStatus
    result: EvaluationResult
    score: FiniteFloat
    feedback: str
    completed_at: AwareDatetime | None


class CreateEvaluationDTO(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=to_camel,
        from_attributes=True,
    )

    result: EvaluationResult = Field(description="Итог проверки: зачёт, незачёт или доработка.")
    score: Annotated[FiniteFloat, Field(ge=0, description="Балл за работу от 0 до max_score.")]
    feedback: str = Field(description="Краткое объяснение оценки для участника.")

    def mark_result(
        self,
        min_score: int,
    ) -> None:
        self.result = (
            EvaluationResult.PASSED if self.score >= min_score else EvaluationResult.FAILED
        )


class UpdateEvaluationDTO(BaseModel):
    result: EvaluationResult | None = Field(
        default=None,
        description="Итог проверки: зачёт, незачёт или доработка.",
    )
    score: FiniteFloat | None = Field(
        default=None,
        ge=0,
        description="Балл за работу от 0 до max_score.",
    )
    feedback: str | None = Field(
        default=None,
        description="Краткое объяснение оценки для участника.",
    )


class EvaluateAssignmentRequest(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=to_camel,
        from_attributes=True,
    )

    content: CreateAssignmentContent
    answers: SubmitAnswers
    rules: VersionRules
