from typing import Any

from pydantic import BaseModel

from src.courses.ai.prompts.generation.structure import (
    COURSE_STRUCTURE_PROMPT,
    LESSON_STRUCTURE_PROMPT,
    MODULE_STRUCTURE_PROMPT,
)
from src.courses.ai.prompts.models import (
    CourseStructure,
    LessonStructure,
    MaterialsInput,
    ModuleStructure,
    StructureResult,
)
from src.courses.infra.services import course_client
from src.llm_service import LLMTextResponse, tool
from src.llm_service.output import ToolOutputStrategy
from src.llm_service.services import LLMTextService

ESTIMATED_LESSONS_PER_MODULE = 10
ESTIMATED_BLOCKS_PER_LESSON = 10
RUBLES_PER_BLOCK = 4


async def _generate_plan[T: BaseModel](materials: str, prompt: str, plan_type: type[T]) -> T:
    agent = LLMTextService(
        client=course_client,
        system_prompt=prompt,
        output_strategy=ToolOutputStrategy(plan_type),
    )
    response: LLMTextResponse[T] = await agent.invoke(
        messages=[{"role": "user", "content": materials}],
    )
    if response.output is None:
        raise ValueError(f"Не получена структура {plan_type.__name__}")
    return response.output


@tool(
    name="generate_course_structure",
    description="""\
    Создает структуру курса с примерной стоимостью в рублях.
    """,
)
async def generate_course_structure(schema: MaterialsInput) -> dict[str, Any]:
    plan = await _generate_plan(schema.materials, COURSE_STRUCTURE_PROMPT, CourseStructure)
    lessons = len(plan.module_descriptions) * ESTIMATED_LESSONS_PER_MODULE
    cost = lessons * ESTIMATED_BLOCKS_PER_LESSON * RUBLES_PER_BLOCK
    return StructureResult(plan=plan, cost=f"{cost} рублей").model_dump(mode="json")


@tool(
    name="generate_module_structure",
    description="""\
    Создает структуру модуля с примерной стоимостью в рублях.
    """,
)
async def generate_module_structure(schema: MaterialsInput) -> dict[str, Any]:
    plan = await _generate_plan(schema.materials, MODULE_STRUCTURE_PROMPT, ModuleStructure)
    cost = len(plan.lessons_descriptions) * ESTIMATED_BLOCKS_PER_LESSON * RUBLES_PER_BLOCK
    return StructureResult(plan=plan, cost=f"{cost} рублей").model_dump(mode="json")


@tool(
    name="generate_lesson_structure",
    description="""\
    Создает структуру урока с примерной стоимостью в рублях.
    """,
)
async def generate_lesson_structure(schema: MaterialsInput) -> dict[str, Any]:
    plan = await _generate_plan(schema.materials, LESSON_STRUCTURE_PROMPT, LessonStructure)
    cost = len(plan.content_plan) * RUBLES_PER_BLOCK
    return StructureResult(plan=plan, cost=f"{cost} рублей").model_dump(mode="json")
