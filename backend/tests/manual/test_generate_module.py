import asyncio
import logging
from uuid import UUID

from langchain_core.runnables import RunnableConfig

from src.core import database
from src.core.tkq import taskiq_broker
from src.courses.ai.helper import invoke_or_resume
from src.courses.ai.schemas.contexts import Context
from src.courses.api.dependencies.agents import get_lesson_agent, get_module_agent

ORGANIZATION_ID = UUID("01a28f24-c6e4-7176-8e4d-a97eef5d9758")
CREATOR_ID = UUID("01a28f24-baf3-7620-9ae4-00da9c950f65")


async def run_module(course_version_id: UUID, rank: str) -> None:
    lesson_graph = get_lesson_agent()
    module_graph = get_module_agent(lesson_agent=lesson_graph)

    result = await invoke_or_resume(
        module_graph,
        input_data={
            "generation_context": Context(
                course_version_id=course_version_id,
                organization_id=ORGANIZATION_ID,
                user_id=CREATOR_ID,
                prompt="Подготовь курс по кадровому учёту и расчёту зарплаты в 1С:ЗУП для начинающих.",
            ),
            "audience_description": (
                "Начинающие пользователи 1С:ЗУП, которые впервые настраивают базу организации."
            ),
            "learning_objectives": [
                "Подготовить базу к ведению кадрового учёта.",
                "Настроить расчёт зарплаты и проверить исходные данные.",
            ],
            "rank": rank,
            "module_description": (
                "Базовая настройка 1С:ЗУП перед началом работы. Раздели материал на 3–4 урока. "
                "Начни со сбора исходных сведений и создания резервной копии. Затем покажи, "
                "как заполнить данные организации и настроить кадровый учёт и расчёт зарплаты. "
                "Заверши практической проверкой готовности базы к вводу первых документов. "
                "Не выдумывай названия пунктов меню, которые зависят от версии программы."
            ),
        },
        config=RunnableConfig(
            configurable={"thread_id": "module_thread_01a28fa0-8fd4-7104-acab-b02b1c88526c"}
        ),
    )
    print(result["module"])


async def main(course_version_id: UUID, rank: str) -> None:
    logging.basicConfig(level=logging.INFO)
    async with database.pool:
        await database.create_checkpointer().setup()
        await taskiq_broker.startup()
        try:
            await run_module(course_version_id, rank)
        finally:
            await taskiq_broker.shutdown()


if __name__ == "__main__":
    asyncio.run(main(UUID("01a28fa0-8fd4-7104-acab-b02b1c88526c"), rank="x"))
