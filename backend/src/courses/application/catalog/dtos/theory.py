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
        description="URL источников, на которые действительно опирается блок. "
        "Если в запросе дан список разрешённых URL, выбирай только из него. "
        "Не выдумывай ссылки; если подходящих источников нет, верни пустой список.",
    )


class TextBlock(ContentBlock):
    content_type: ContentType = Field(
        default=ContentType.TEXT,
        description="Для текстового блока укажи 'text'. Используй этот блок "
        "для объяснения понятия или темы урока в Markdown.",
    )
    md_content: str = Field(
        description="Текст теоретического материала в Markdown. Объясни понятия, "
        "связи и выводы на уровне учащегося. Используй подзаголовки, списки и примеры, "
        "если они помогают понять материал.",
    )


class VideoBlock(ContentBlock):
    content_type: ContentType = Field(
        default=ContentType.VIDEO,
        description="Для видеоблока укажи 'video'. Используй его, чтобы сослаться "
        "на видео, которое дополняет теорию урока.",
    )
    url: str = Field(
        description="URL самого видео или страницы, на которой его можно посмотреть. "
        "Укажи существующую ссылку без Markdown-разметки; не выдумывай URL.",
    )
    description: str = Field(
        description="Краткая аннотация для учащегося: что показывает видео, "
        "как оно связано с уроком и на что стоит обратить внимание при просмотре.",
    )


class ImageBlock(ContentBlock):
    content_type: ContentType = Field(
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
    content_type: ContentType = Field(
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
        "как работают его ключевые части и какое понятие урока он демонстрирует.",
    )


class MermaidBlock(ContentBlock):
    content_type: ContentType = Field(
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
        description="Один вопрос для самопроверки по материалу урока. "
        "Сформулируй его однозначно, без подсказки, раскрывающей ответ.",
    )
    answer: str = Field(
        description="Эталонный ответ именно на этот вопрос. Дай прямой ответ "
        "и добавь краткое обоснование, если оно помогает проверить понимание.",
    )


class QuizBlock(ContentBlock):
    content_type: ContentType = Field(
        default=ContentType.QUIZ,
        description="Для блока самопроверки укажи 'quiz'. Используй его, чтобы "
        "учащийся мог проверить понимание материала урока по вопросам и ответам.",
    )
    questions: list[Question] = Field(
        default_factory=list,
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
    content_type: ContentType = Field(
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
    content_type: ContentType = Field(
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
    content_type: ContentType = Field(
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
    | VideoBlock
    | ImageBlock
    | CodeBlock
    | QuizBlock
    | MermaidBlock
    | MathBlock
    | ChemicalBlock
    | MusicalBlock
)
