import asyncio
from uuid import UUID, uuid4

from langchain_core.runnables import RunnableConfig

from src.core.database import checkpointer
from src.core.tkq import taskiq_broker
from src.courses.ai.agents.theorist import call_theory_agent
from src.courses.ai.generation.lesson import (
    LessonAgent,
    build_lesson_graph,
)
from src.courses.ai.schemas.contexts import Context
from src.courses.api.dependencies.repos import get_vector_repo
from src.courses.infra.catalog.database.repos.lesson import SqlLessonRepository

ORGANIZATION_ID = UUID("01a26674-a841-71cd-b081-f7cfa8d9fa10")
CREATOR_ID = UUID("01a26674-9c36-7035-bb8a-36184ef652ea")
COURSE_VERSION_ID = UUID("01a2884b-869a-7144-9dbf-c3a6bd94daf1")


async def run_lesson(lesson: dict) -> None:
    lesson_agent = LessonAgent(lesson_repo=SqlLessonRepository, vector_repo=get_vector_repo())
    lesson_graph = build_lesson_graph(
        agent=lesson_agent,
        checkpointer=checkpointer,  # pyright: ignore[reportArgumentType]
    )
    result = await lesson_graph.ainvoke(
        {
            "generation_context": Context(
                course_version_id=COURSE_VERSION_ID,
                organization_id=ORGANIZATION_ID,
                user_id=CREATOR_ID,
                prompt=lesson["prompt"],
            ),
            "module_id": lesson["module_id"],
            "audience_description": lesson["audience_description"],
            "learning_objectives": lesson["learning_objectives"],
            "rank": "C",
            "lesson_description": lesson["lesson_description"],
        },
        config=RunnableConfig(
            configurable={"thread_id": "lesson_thread_01a2884b-869a-7144-9dbf-c3a6bd94daf1"}
        ),
    )
    print(f"=== {lesson['label']} ===")
    print(result)


PQC_MODULE_ID = UUID("01a2884b-869a-7144-9dbf-c3a702c4ef5b")


async def main():
    await taskiq_broker.startup()
    await run_lesson(
        {
            # При использовании укажи UUID курса и модуля для 1С:ЗУП.
            "module_id": PQC_MODULE_ID,
            "audience_description": (
                "Начинающие пользователи 1С:ЗУП, которым нужно подготовить "
                "информационную базу к кадровому учёту и расчёту зарплаты."
            ),
            "learning_objectives": [
                "Определять, какие сведения нужны до начала настройки 1С:ЗУП.",
                "Заполнять основные сведения об организации.",
                "Проверять базовые настройки кадрового учёта и расчёта зарплаты.",
                "Проверять готовность базы к вводу первых документов.",
            ],
            "lesson_description": (
                "Базовая настройка 1С:ЗУП актуальной редакции перед началом работы. "
                "Покажи, как подготовить исходные сведения и резервную копию базы, "
                "заполнить данные организации, проверить настройки кадрового учёта "
                "и расчёта зарплаты, а затем внести необходимые начальные данные. "
                "Объясняй назначение каждого шага простым языком. Не выдумывай "
                "точные названия пунктов меню, если они зависят от версии программы. "
                "Заверши урок чек-листом проверки перед вводом первых документов."
            ),
            "prompt": (
                "Спланируй структуру урока по базовой настройке 1С:ЗУП актуальной "
                "редакции перед началом работы для начинающих пользователей. "
                "Сформируй 4–5 контент-блоков: подготовка исходных сведений и копии "
                "базы, данные организации, настройки кадрового учёта и зарплаты, "
                "начальные данные и итоговая проверка. Для каждого блока напиши "
                "понятный подробный промпт и выбери подходящий тип блока. "
                "Не указывай номер урока и не выдумывай зависящие от версии "
                "названия пунктов меню."
            ),
            "label": "Базовая настройка 1С:ЗУП",
        },
    )


if __name__ == "__main__":
    asyncio.run(main())
