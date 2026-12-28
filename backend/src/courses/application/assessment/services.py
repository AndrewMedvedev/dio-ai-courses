from uuid import UUID

from src.courses.application.assessment.dtos.answer import MultipleChoiceAnswer
from src.courses.application.assessment.dtos.assignment import CreateAssignmentDTO
from src.courses.application.assessment.dtos.evaluation import CreateEvaluationDTO
from src.courses.application.assessment.dtos.version import MultipleChoiceTestContent, VersionRules
from src.courses.application.assessment.repos.assignment import AssignmentRepository
from src.courses.application.assessment.repos.version import VersionRepository
from src.courses.domain.assessment.entities import Assignment, AssignmentVersion
from src.courses.domain.assessment.enums import (
    AssignmentSource,
    AssignmentStatus,
    EvaluationResult,
    UnitType,
)


async def create_assignment_with_version(
    unit_id: UUID,
    unit_type: UnitType,
    dto: CreateAssignmentDTO,
    source: AssignmentSource,
    assignment_repo: AssignmentRepository,
    version_repo: VersionRepository,
) -> tuple[Assignment, AssignmentVersion]:
    assignment = Assignment(
        type=dto.type,
        source=source,
        status=AssignmentStatus.PUBLISHED
        if source is AssignmentSource.AI
        else AssignmentStatus.DRAFT,
        unit_id=unit_id,
        unit_type=unit_type,
    )
    version = AssignmentVersion(
        assignment_id=assignment.id,
        version=1,
        title=dto.title,
        description=dto.description,
        content=dto.content.model_dump(mode="json"),
        rules=dto.rules.model_dump(mode="json"),
    )

    await assignment_repo.create(assignment)
    await version_repo.create(version)
    return assignment, version


def validate_question_indices(
    indices: list[int],
    questions_count: int,
) -> None:
    if len(indices) != len(set(indices)):
        raise ValueError("Обнаружены повторяющиеся ответы на вопрос")

    if any(index >= questions_count for index in indices):
        raise ValueError("Указан несуществующий вопрос")


def evaluate_multiple_choice(
    content: MultipleChoiceTestContent,
    answers: MultipleChoiceAnswer,
    rules: VersionRules,
) -> CreateEvaluationDTO:
    validate_question_indices(
        [item.question_index for item in answers.responses],
        len(content.questions),
    )

    responses: dict[int, int] = {}

    for response in answers.responses:
        question = content.questions[response.question_index]

        if response.option_index >= len(question.options):
            raise ValueError("Указан несуществующий вариант ответа")

        responses[response.question_index] = response.option_index

    incorrect = [
        index + 1
        for index, question in enumerate(content.questions)
        if responses.get(index) != question.correct_answer
    ]

    total = len(content.questions)
    correct = total - len(incorrect)
    score = rules.max_score * correct / total

    feedback = f"Правильных ответов: {correct} из {total}."

    if incorrect:
        feedback += f" Ошибки или пропуски в вопросах: {', '.join(map(str, incorrect))}."

    return CreateEvaluationDTO(
        score=score,
        result=(EvaluationResult.PASSED if score >= rules.min_score else EvaluationResult.FAILED),
        feedback=feedback,
    )
