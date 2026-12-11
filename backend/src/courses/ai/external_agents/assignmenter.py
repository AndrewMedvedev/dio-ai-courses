import json
from secrets import choice
from uuid import UUID

from pydantic import BaseModel, JsonValue

from src.courses.ai.prompts.practice.assignment import (
    CHECK_DETAILED_ANSWER,
    CHECK_MULTIPLE_CHOICE,
    CHECK_PRACTICE,
    CREATE_DETAILED_ANSWER,
    CREATE_MULTIPLE_CHOICE,
    CREATE_PRACTICE,
    GENERATION_RULES,
    REVIEW_RULES,
)
from src.courses.application.assessment.dtos.evaluation import CreateEvaluationDTO
from src.courses.application.assessment.dtos.version import (
    CreateAssignmentContent,
    DetailedAnswerTestContent,
    MultipleChoiceTestContent,
    PracticeContent,
    VersionRules,
)
from src.courses.application.catalog.repos import BasicCourseRepository
from src.courses.domain.assessment.enums import AssignmentType, EvaluationResult
from src.courses.domain.catalog.vo import TestType
from src.courses.infra.services import course_client
from src.llm_service import LLMTextService
from src.llm_service.output import ToolOutputStrategy
from src.shared.domain.exceptions import NotFoundError


async def generate(
    unit_repo: BasicCourseRepository,
    unit_id: UUID,
    assignment_type: AssignmentType,
    *,
    test_type: TestType | None = None,
) -> CreateAssignmentContent:
    if assignment_type == AssignmentType.PRACTICE and test_type is not None:
        raise ValueError("Формат теста нельзя указать для практики")

    context = await unit_repo.read_assignment_context(unit_id)
    if context is None:
        raise NotFoundError("Учебный юнит не найден")

    if assignment_type == AssignmentType.PRACTICE:
        return await _invoke(PracticeContent, GENERATION_RULES, CREATE_PRACTICE, context)

    selected = test_type if test_type is not None else choice(tuple(TestType))
    if selected == TestType.MULTIPLE_CHOICE:
        return await _invoke(
            MultipleChoiceTestContent,
            GENERATION_RULES,
            CREATE_MULTIPLE_CHOICE,
            context,
        )

    return await _invoke(
        DetailedAnswerTestContent,
        GENERATION_RULES,
        CREATE_DETAILED_ANSWER,
        context,
    )


async def evaluate(
    content: CreateAssignmentContent,
    answers: dict[str, JsonValue],
    rules: VersionRules,
) -> CreateEvaluationDTO:
    if rules.min_score > rules.max_score:
        raise ValueError("Проходной балл превышает максимальный")

    match content:
        case PracticeContent():
            prompt = CHECK_PRACTICE
        case MultipleChoiceTestContent():
            prompt = CHECK_MULTIPLE_CHOICE
        case DetailedAnswerTestContent():
            prompt = CHECK_DETAILED_ANSWER

    review = await _invoke(
        CreateEvaluationDTO,
        REVIEW_RULES,
        prompt,
        {
            "assignment": content.model_dump(mode="json"),
            "answers": answers,
            "min_score": rules.min_score,
            "max_score": rules.max_score,
        },
    )

    review.result = (
        EvaluationResult.PASSED if review.score >= rules.min_score else EvaluationResult.FAILED
    )
    return review


async def _invoke[T: BaseModel](
    schema: type[T],
    rules: str,
    prompt: str,
    payload: dict[str, JsonValue],
) -> T:
    service = LLMTextService(
        client=course_client,
        system_prompt=f"{rules}\n\n{prompt}",
        output_strategy=ToolOutputStrategy(schema),
    )
    response = await service.invoke(
        messages=[
            {
                "role": "user",
                "content": json.dumps(payload, ensure_ascii=False, allow_nan=False),
            }
        ]
    )
    return schema.model_validate(response.output)
