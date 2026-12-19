from src.courses.application.assessment.dtos.answer import MultipleChoiceAnswer
from src.courses.application.assessment.dtos.evaluation import CreateEvaluationDTO
from src.courses.application.assessment.dtos.version import MultipleChoiceTestContent, VersionRules
from src.courses.domain.assessment.enums import EvaluationResult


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
