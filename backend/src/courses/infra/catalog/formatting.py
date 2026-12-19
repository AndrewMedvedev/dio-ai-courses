from pydantic import TypeAdapter

from src.courses.application.catalog.dtos import AnyContentBlock
from src.courses.domain.catalog.entities import Lesson
from src.courses.domain.catalog.enums import ContentType

_content_blocks = TypeAdapter(list[AnyContentBlock])


def get_content_blocks_context(content_blocks: list[AnyContentBlock]) -> str:
    context = "## Теоретический материал\n\n"
    for content_block in content_blocks:
        context += f"### {content_block.content_type.value}\n"
        match content_block.content_type:
            case ContentType.TEXT:
                context += f"{content_block.md_content}\n\n"  # type: ignore
            case ContentType.QUIZ:
                context += (
                    "Вопросы для самопроверки:\n"
                    f" - {
                        '\n - '.join(
                            [
                                f'вопрос: {item.question}; ответ: {item.answer}'
                                for item in content_block.questions  # pyright: ignore[reportAttributeAccessIssue]
                            ]
                        )
                    }"
                )
            case ContentType.PROGRAM_CODE:
                context += (
                    f"```{content_block.language}\n{content_block.code}\n```\n\n"  # type: ignore
                    f"Объяснение: {content_block.explanation}"  # type: ignore
                )
            case ContentType.MERMAID:
                context += (
                    f"Название диаграммы: {content_block.title}\n"  # type: ignore
                    f"Диаграмма:\n{content_block.md_content}\n"  # type: ignore
                    f"Объяснение: {content_block.explanation}"  # type: ignore
                )
            case (
                ContentType.MATH_FORMULA
                | ContentType.CHEMICAL_FORMULA
                | ContentType.MUSICAL_NOTATION
            ):
                context += (
                    f"Формула:\n{content_block.formula}\n"  # type: ignore
                    f"Объяснение: {content_block.explanation}"  # type: ignore
                )

        context += "\n\n"
    return context


def get_lesson_context(
    lesson: Lesson,
    include_content_blocks: bool = True,
) -> str:
    """Получение LLM-friendly контекста текущего урока в Markdown формате."""

    context = (
        f"# Урок '{lesson.title}'\n"
        f"**Описание**: {lesson.description}\n\n"
        "**Цели обучения**:\n"
        f" - {f'{lesson.learning_objectives}'}"
        "\n\n"
    )
    if lesson.content_blocks and include_content_blocks:
        context += get_content_blocks_context(
            _content_blocks.validate_python(lesson.content_blocks)
        )

    return context
