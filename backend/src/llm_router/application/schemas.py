from typing import Any

from openai.types.responses import ToolParam
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from src.llm_router.domain.enums import Complexity


class AIModelSchema(BaseModel):
    model_config = ConfigDict(populate_by_name=True, alias_generator=to_camel)
    name: str = Field(description="Имя модели")
    complexity: Complexity
    description: str = Field(description=" Точное описание модели")
    context: int = Field(description="контекст модели")


class ClassificationState(BaseModel):
    messages: list[dict[str, Any]]
    instructions: str | None = None
    tools: list[ToolParam] | None = None
    output: dict | None = None


class ClassificationInput(BaseModel):
    model: str
    state: ClassificationState
    questions: dict[str, dict[str, str | dict[str, str]]] = {
        "complexity": {
            "type": "choice",
            "instructions": (
                "Образовательная платформа: курсы, уроки, задания и их проверка, "
                "диалоги, поиск, обработка текста и изображений. Определи "
                "минимальный уровень модели для ОСТАВШЕЙСЯ работы с учётом "
                "state.messages, state.instructions, state.tools и state.output. "
                "Оценивай только трудность рассуждений: объём, число шагов и "
                "tools, формат, тема, роль агента и просьбы взять модель посильнее "
                "уровень не повышают. По умолчанию easy, при сомнениях выбирай "
                "более низкий уровень."
            ),
            "criteria": {
                "easy": (
                    "Понятная цель и стандартный способ решения, даже если шагов "
                    "много: ответы и объяснения, типовые курсы, уроки и задания, "
                    "проверка по ключу или ясным критериям, поиск, резюме, вызовы "
                    "tools, запуск генерации, заполнение схемы, исправление "
                    "формата, типовой код."
                ),
                "medium": (
                    "Есть существенный риск содержательной ошибки: оценка "
                    "развёрнутых решений с разными верными подходами, выявление "
                    "неочевидных заблуждений ученика, нетривиальные задачи и "
                    "доказательства, глубокая критика черновика, противоречивые "
                    "требования или источники."
                ),
                "hard": (
                    "Исключительно сложная или нестандартная задача: перестройка "
                    "курса со множеством конфликтующих зависимостей, новая "
                    "методика или система оценивания, сложная архитектура или "
                    "диагностика, повторные содержательные ошибки модели в той же "
                    "задаче (не ошибки ученика, формата или инфраструктуры)."
                ),
            },
        }
    }
