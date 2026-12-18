# pyright: reportOptionalMemberAccess=false

from typing import Any

import logging

from pydantic import BaseModel, Field

from src.courses.ai.prompts.generation.structure import (
    COURSE_STRUCTURE_PROMPT,
    LESSON_STRUCTURE_PROMPT,
    MODULE_STRUCTURE_PROMPT,
)
from src.courses.ai.prompts.models import (
    CourseStructure,
    LessonStructure,
    ModuleStructure,
)
from src.courses.infra.services import course_client
from src.llm_service import LLMTextResponse, tool
from src.llm_service.output import ToolOutputStrategy
from src.llm_service.services import LLMTextService

logger = logging.getLogger(__name__)


class MaterialsInput(BaseModel):
    materials: str = Field(description="Собранные данные в ходе интервью с пользователем")


@tool(
    name="generate_course_structure",
    description="""\
    Создает структуру курса с примерной стоимостью в рублях.
    """,
)
async def generate_course_structure(schema: MaterialsInput) -> dict[str, dict[str, Any] | str]:
    agent = LLMTextService(
        client=course_client,
        system_prompt=COURSE_STRUCTURE_PROMPT,
        output_strategy=ToolOutputStrategy(CourseStructure),
    )
    response: LLMTextResponse[CourseStructure] = await agent.invoke(
        messages=[
            {
                "role": "user",
                "content": schema.materials,
            },
        ],
    )
    if response.output is None:
        raise ValueError
    return {
        "plan": response.output.model_dump(mode="json"),
        "cost": f"{len(response.output.module_descriptions) * 10 * 10 * 4} рублей",
    }


@tool(
    name="generate_module_structure",
    description="""\
    Создает структуру модуля с примерной стоимостью в рублях.
    """,
)
async def generate_module_structure(schema: MaterialsInput) -> dict[str, dict[str, Any] | str]:
    agent = LLMTextService(
        client=course_client,
        system_prompt=MODULE_STRUCTURE_PROMPT,
        output_strategy=ToolOutputStrategy(ModuleStructure),
    )
    response: LLMTextResponse[ModuleStructure] = await agent.invoke(
        messages=[
            {
                "role": "user",
                "content": schema.materials,
            },
        ],
    )
    if response.output is None:
        raise ValueError
    return {
        "plan": response.output.model_dump(mode="json"),
        "cost": f"{len(response.output.lessons_descriptions) * 10 * 4} рублей",
    }


@tool(
    name="generate_lesson_structure",
    description="""\
    Создает структуру урока с примерной стоимостью в рублях.
    """,
)
async def generate_lesson_structure(schema: MaterialsInput) -> dict[str, dict[str, Any] | str]:
    agent = LLMTextService(
        client=course_client,
        system_prompt=LESSON_STRUCTURE_PROMPT,
        output_strategy=ToolOutputStrategy(LessonStructure),
    )
    response: LLMTextResponse[LessonStructure] = await agent.invoke(
        messages=[
            {
                "role": "user",
                "content": schema.materials,
            },
        ],
    )
    if response.output is None:
        raise ValueError
    return {
        "plan": response.output.model_dump(mode="json"),
        "cost": f"{len(response.output.content_plan) * 4} рублей",
    }
