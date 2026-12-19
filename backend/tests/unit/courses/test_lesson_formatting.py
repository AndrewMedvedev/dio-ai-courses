import json
from uuid import uuid4

from src.courses.application.catalog.dtos.theory import Question, QuizBlock, TextBlock
from src.courses.domain.catalog.entities import Lesson
from src.courses.infra.catalog.formatting import get_lesson_context


def test_lesson_context_from_json_blocks():
    blocks = [
        TextBlock(md_content="Текст урока"),
        QuizBlock(questions=[Question(question="2 + 2?", answer="4")]),
    ]
    lesson = Lesson(
        module_id=uuid4(),
        title="Сложение",
        description="",
        rank="a",
        content_blocks=json.loads(json.dumps([block.model_dump(mode="json") for block in blocks])),
    )

    context = get_lesson_context(lesson)
    assert "Текст урока" in context
    assert "вопрос: 2 + 2?; ответ: 4" in context
    assert "Текст урока" not in get_lesson_context(lesson, include_content_blocks=False)
