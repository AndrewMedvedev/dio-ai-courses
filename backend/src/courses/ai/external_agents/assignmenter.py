from typing import Any

import base64
import secrets
from uuid import UUID

from ddf.application.exceptions import NotFoundError
from pydantic import BaseModel

from src.courses.ai.prompts.practice.common import GeneratedAssignment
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
from src.courses.application.assessment.dtos.assignment import CreateAssignmentDTO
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
) -> CreateAssignmentDTO:
    context = await unit_repo.read_assignment_context(unit_id)
    if context is None:
        raise NotFoundError("Учебный юнит не найден")

    if assignment_type == AssignmentType.PRACTICE:
        schema = GeneratedAssignment[PracticeContent]
        prompt = FILE_UPLOAD_PROMPT
    else:
        test_type = secrets.choice(tuple(TestType))
        schema, prompt = KNOWLEDGE_CONFIG[test_type]

    generated = await _invoke(schema=schema, system_prompt=prompt, payload={"context": context})
    return CreateAssignmentDTO(
        type=assignment_type,
        title=generated.title,
        description=generated.description,
        content=generated.content,
        rules=generated.rules,
    )


async def evaluate(
    content: CreateAssignmentContent,
    answers: SubmitAnswers,
    rules: VersionRules,
) -> CreateEvaluationDTO:
    if rules.min_score > rules.max_score:
        raise ValueError("Проходной балл превышает максимальный")

    match content, answers:
        case MultipleChoiceTestContent(), MultipleChoiceAnswer():
            return evaluate_multiple_choice(content, answers, rules)

        case DetailedAnswerTestContent(), DetailedAnswerAnswer():
            validate_question_indices(
                [item.question_index for item in answers.responses],
                len(content.questions),
            )

            answer = answers
            prompt = TEST_CHECKER_PROMPT

        case PracticeContent(), FilePracticeAnswer():
            if not content.evaluation_criteria:
                raise ValueError("Не указаны критерии оценки практики")

            file = await download_file(answers.stored_object_id)

            if not file:
                raise ValueError("Файл практической работы пуст")
            answer = base64.b64encode(file).decode("ascii")
            prompt = PRACTICE_FILE_CHECKER_PROMPT

        case _:
            raise ValueError("Тип ответа не соответствует типу задания")

    review = await _invoke(
        schema=CreateEvaluationDTO,
        system_prompt=prompt,
        payload={
            "assignment": content.model_dump_json(),
            "answer": answer,
            "min_score": rules.min_score,
            "max_score": rules.max_score,
        },
    )
    if review.score > rules.max_score:
        raise ValueError("Оценка превышает максимальный балл")

    review.mark_result(rules.min_score)
    return review


async def _invoke[T: BaseModel](
    *,
    schema: type[T],
    system_prompt: str,
    payload: dict[str, Any],
) -> T:
    service = LLMTextService(
        client=course_client,
        system_prompt=system_prompt,
        output_strategy=ToolOutputStrategy(schema),
    )

    response = await service.invoke(messages=[{"role": "user", "content": str(payload)}])
    return schema.model_validate(response.output)
