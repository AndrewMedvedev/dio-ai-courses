import base64
import json
import secrets
from uuid import UUID

from ddf.application.exceptions import NotFoundError
from pydantic import BaseModel, JsonValue

from src.courses.ai.prompts.practice.file_upload import (
    FILE_UPLOAD_PROMPT,
    PRACTICE_FILE_CHECKER_PROMPT,
)
from src.courses.ai.prompts.practice.testing import (
    KNOWLEDGE_CONFIG,
    TEST_CHECKER_PROMPT,
)
from src.courses.application.assessment.dtos.answer import (
    DetailedAnswerAnswer,
    FilePracticeAnswer,
    MultipleChoiceAnswer,
    SubmitAnswers,
)
from src.courses.application.assessment.dtos.evaluation import CreateEvaluationDTO
from src.courses.application.assessment.dtos.version import (
    CreateAssignmentContent,
    DetailedAnswerTestContent,
    MultipleChoiceTestContent,
    PracticeContent,
    VersionRules,
)
from src.courses.application.assessment.services import (
    evaluate_multiple_choice,
    validate_question_indices,
)
from src.courses.application.catalog.repos import BasicCourseRepository
from src.courses.domain.assessment.enums import (
    AssignmentType,
    TestType,
)
from src.courses.infra.assessment.external_apis import download_file
from src.courses.infra.services import course_client
from src.llm_service import LLMTextService
from src.llm_service.output import ToolOutputStrategy


async def generate(
    unit_repo: BasicCourseRepository,
    unit_id: UUID,
    assignment_type: AssignmentType,
    materials: str | None = None,
) -> CreateAssignmentContent:
    context = await unit_repo.read_assignment_context(unit_id)
    if context is None:
        raise NotFoundError("Учебный юнит не найден")
    payload: dict[str, JsonValue] = {
        "context": context,
        "materials": (materials or "").strip() or None,
    }
    if assignment_type != AssignmentType.TEST:
        return await _invoke(
            schema=PracticeContent,
            system_prompt=FILE_UPLOAD_PROMPT,
            payload=payload,
        )

    test_type = secrets.choice(tuple(TestType))
    config = KNOWLEDGE_CONFIG[test_type]

    return await _invoke(
        schema=config["response_format"],
        system_prompt=config["system_prompt"],
        payload=payload,
    )


async def evaluate(
    content: CreateAssignmentContent,
    answers: SubmitAnswers,
    rules: VersionRules,
) -> CreateEvaluationDTO:
    if rules.min_score > rules.max_score:
        raise ValueError("Проходной балл превышает максимальный")

    payload: dict[str, JsonValue] = {
        "assignment": content.model_dump(mode="json"),
        "min_score": rules.min_score,
        "max_score": rules.max_score,
    }

    match content, answers:
        case MultipleChoiceTestContent(), MultipleChoiceAnswer():
            return evaluate_multiple_choice(content, answers, rules)

        case DetailedAnswerTestContent(), DetailedAnswerAnswer():
            validate_question_indices(
                [item.question_index for item in answers.responses],
                len(content.questions),
            )

            payload["answer"] = answers.model_dump(mode="json")

            review = await _invoke(
                schema=CreateEvaluationDTO,
                system_prompt=TEST_CHECKER_PROMPT,
                payload=payload,
            )

        case PracticeContent(), FilePracticeAnswer():
            if not content.evaluation_criteria:
                raise ValueError("Не указаны критерии оценки практики")

            file = await download_file(answers.stored_object_id)

            if not file:
                raise ValueError("Файл практической работы пуст")
            payload["answer"] = base64.b64encode(file).decode("ascii")
            review = await _invoke(
                schema=CreateEvaluationDTO,
                system_prompt=PRACTICE_FILE_CHECKER_PROMPT,
                payload=payload,
            )

        case _:
            raise ValueError("Тип ответа не соответствует типу задания")

    if review.score > rules.max_score:
        raise ValueError("Оценка превышает максимальный балл")

    review.mark_result(rules.min_score)
    return review


async def _invoke[T: BaseModel](
    *,
    schema: type[T],
    system_prompt: str,
    payload: dict[str, JsonValue],
) -> T:
    service = LLMTextService(
        client=course_client,
        system_prompt=system_prompt,
        output_strategy=ToolOutputStrategy(schema),
    )

    response = await service.invoke(
        messages=[
            {
                "role": "user",
                "content": json.dumps(
                    payload,
                    ensure_ascii=False,
                    allow_nan=False,
                ),
            }
        ]
    )

    return schema.model_validate(response.output)
