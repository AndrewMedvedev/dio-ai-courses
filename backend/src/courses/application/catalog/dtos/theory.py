from typing import Literal

from abc import ABC

from pydantic import BaseModel, Field

from src.courses.domain.catalog.enums import ContentType


class ContentBlock(ABC, BaseModel):
    content_type: ContentType = Field(
        description="Тип блока теоретического материала. Определяет, какие поля "
        "содержат материал и как его следует отображать.",
    )
    ai_generated: bool = Field(
        default=True,
        description="Происхождение содержимого блока: true — материал сгенерирован ИИ, "
        "false — материал не был сгенерирован ИИ.",
    )
    sources: list[str] = Field(
        default_factory=list,
        description=(
            "Источники блока: URL или описание документа. При генерации верни только "
            "ID использованных фактов: сервер подставит источники."
        ),
    )


class TextBlock(ContentBlock):
    content_type: Literal[ContentType.TEXT] = Field(
        default=ContentType.TEXT,
        description="Для текстового блока укажи 'text'. Используй этот блок "
        "для объяснения понятия или темы урока в Markdown.",
    )
    md_content: str = Field(
        description="Фрагмент урока в Markdown на уровне аудитории. Раскрой только задачу "
        "блока: объясни связь, разбери пример или ошибку. Для итога кратко обобщи "
        "изученное без новой теории. Не повторяй введение и соседние объяснения. "
        "Не добавляй самостоятельные задания и вопросы с ответами для самопроверки.",
    )


class ImageBlock(ContentBlock):
    content_type: Literal[ContentType.IMAGE] = Field(
        default=ContentType.IMAGE,
        description="Для блока с изображением укажи 'image'. Используй его, "
        "чтобы показать иллюстрацию к теоретическому материалу.",
    )
    image_id: str = Field(
        description="Строковый идентификатор изображения, полученный при его "
        "генерации или выборе. Не подставляй вместо него URL, подпись или "
        "промпт для генерации и не выдумывай идентификатор.",
    )


class CodeBlock(ContentBlock):
    content_type: Literal[ContentType.PROGRAM_CODE] = Field(
        default=ContentType.PROGRAM_CODE,
        description="Для блока с примером кода укажи 'program_code'. "
        "Используй его, чтобы показать применение изучаемого понятия на практике.",
    )
    language: str = Field(
        description="Идентификатор языка программирования для подсветки синтаксиса, "
        "например 'python', 'javascript' или 'sql'. Он должен соответствовать полю code.",
    )
    code: str = Field(
        description="Исходный код примера на языке из поля language. Сохраняй отступы "
        "и переносы строк. Не добавляй Markdown-ограждения или отдельную строку "
        "с названием языка.",
    )
    explanation: str = Field(
        description="Пояснение для учащегося: какую задачу решает пример, "
        "как работают его ключевые части и по какому признаку проверить результат.",
    )


class MermaidBlock(ContentBlock):
    content_type: Literal[ContentType.MERMAID] = Field(
        default=ContentType.MERMAID,
        description="Для блока с диаграммой укажи 'mermaid'. Используй его, "
        "чтобы наглядно показать процесс, структуру или связи между понятиями.",
    )
    title: str = Field(
        description="Короткий заголовок для учащегося, называющий процесс, "
        "структуру или связи, показанные на диаграмме.",
    )
    md_content: str = Field(
        description="Только исходный код диаграммы в синтаксисе Mermaid, "
        "начиная с объявления её типа. Не добавляй Markdown-ограждения, "
        "отдельную строку 'mermaid', директивы инициализации или поясняющий текст.",
    )
    explanation: str = Field(
        description="Как читать диаграмму: обозначь ключевые элементы и связи "
        "между ними и сформулируй вывод, который должен сделать учащийся.",
    )


class Question(BaseModel):
    question: str = Field(
        description="Один открытый вопрос по уже объяснённому материалу. Укажи необходимые "
        "условия без подсказок, вариантов ответа и требования выполнить практическую работу.",
    )
    answer: str = Field(
        description="Прямой ответ на этот вопрос и краткое объяснение причины, "
        "связи или условия, которое определяет ответ.",
    )


class QuizBlock(ContentBlock):
    content_type: Literal[ContentType.QUIZ] = Field(
        default=ContentType.QUIZ,
        description="Для блока самопроверки укажи 'quiz'. Используй его, чтобы "
        "учащийся мог проверить понимание материала урока по вопросам и ответам.",
    )
    questions: list[Question] = Field(
        min_length=1,
        description="Список пар «вопрос — эталонный ответ». Каждый вопрос должен "
        "проверять конкретное понятие или вывод из материала урока.",
    )


class FormulaBlock(ContentBlock):
    formula: str = Field(
        description="Исходная запись выражения в синтаксисе, подходящем для "
        "конкретного типа блока. Поясняющий текст вынеси в поле explanation.",
    )
    explanation: str = Field(
        description="Пояснение для учащегося: что означает запись, как её читать "
        "и как она связана с темой урока.",
    )


class MathBlock(FormulaBlock):
    content_type: Literal[ContentType.MATH_FORMULA] = Field(
        default=ContentType.MATH_FORMULA,
        description="Для блока с математической, физической или логической "
        "формулой укажи 'math_formula'.",
    )
    formula: str = Field(
        description="Математическое, физическое или логическое выражение "
        "в LaTeX. Помести сюда только запись выражения, без Markdown-ограждений "
        "и поясняющего текста.",
    )
    explanation: str = Field(
        description="Объясни смысл формулы, обозначения и, где применимо, "
        "единицы измерения и условия, при которых формула верна.",
    )


class ChemicalBlock(FormulaBlock):
    content_type: Literal[ContentType.CHEMICAL_FORMULA] = Field(
        default=ContentType.CHEMICAL_FORMULA,
        description="Для блока с формулой вещества или уравнением реакции "
        "укажи 'chemical_formula'.",
    )
    formula: str = Field(
        description=r"Формула вещества или уравнение реакции в синтаксисе mhchem. "
        r"Используй команду \ce{...} без внешних математических разделителей "
        r"и Markdown-ограждений.",
    )
    explanation: str = Field(
        description="Объясни, что обозначает химическая запись. Для уравнения "
        "реакции назови реагенты и продукты и при необходимости объясни коэффициенты.",
    )


class MusicalBlock(FormulaBlock):
    content_type: Literal[ContentType.MUSICAL_NOTATION] = Field(
        default=ContentType.MUSICAL_NOTATION,
        description="Для блока с нотной записью укажи 'musical_notation'. "
        "Используй его для записи гаммы, мелодии или ритмического примера.",
    )
    formula: str = Field(
        description="Нотная запись в ABC-нотации, пригодная для рендеринга через "
        "abcjs. Включи необходимые заголовки и саму запись, без Markdown-ограждений.",
    )
    explanation: str = Field(
        description="Объясни, какой музыкальный пример записан и на что "
        "учащемуся стоит обратить внимание: например, на тональность, ритм "
        "или движение мелодии.",
    )


AnyContentBlock = (
    TextBlock
    | ImageBlock
    | CodeBlock
    | QuizBlock
    | MermaidBlock
    | MathBlock
    | ChemicalBlock
    | MusicalBlock
)
