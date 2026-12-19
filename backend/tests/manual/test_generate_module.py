import asyncio
import logging
from uuid import UUID

from langchain_core.runnables import RunnableConfig

from src.core import database
from src.core.tkq import taskiq_broker
from src.courses.ai.helper import invoke_or_resume
from src.courses.ai.schemas.contexts import Context
from src.courses.api.dependencies.agents import get_lesson_agent, get_module_agent
from src.courses.api.dependencies.repos import get_vector_repo

ORGANIZATION_ID = UUID("01a26674-a841-71cd-b081-f7cfa8d9fa10")
CREATOR_ID = UUID("01a26674-9c36-7035-bb8a-36184ef652ea")


async def run_module(course_version_id: UUID, rank: str) -> None:
    lesson_graph = get_lesson_agent(vector_repo=get_vector_repo())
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
            configurable={"thread_id": "module_thread_2f1e16cf-9497-4c4f-b248-d71f017f5e42"}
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
    asyncio.run(main(UUID("01a2884b-869a-7144-9dbf-c3a6bd94daf1"), rank="x"))
