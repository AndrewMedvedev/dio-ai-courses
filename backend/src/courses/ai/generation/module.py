from typing import Any, NotRequired, TypedDict

import logging
import time
from asyncio import Semaphore, TaskGroup
from collections.abc import Callable
from uuid import UUID

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import session_factory
from src.courses.ai.generation.lesson import LessonAgentState
from src.courses.ai.prompts.generation.structure import (
    MODULE_STRUCTURE_PROMPT,
    MODULE_STRUCTURE_REQUEST,
)
from src.courses.ai.prompts.models import ModuleStructure
from src.courses.ai.schemas.contexts import Context
from src.courses.ai.serialization import typed_node
from src.courses.application.catalog.repos import (
    ModuleRepository,
)
from src.courses.domain.catalog.entities import (
    Lesson,
    Module,
)
from src.courses.domain.catalog.ranking import (
    generate_ranks,
)
from src.courses.infra.services import course_client
from src.llm_service import LLMTextService
from src.llm_service.output import ToolOutputStrategy

from ..helper import invoke_or_resume

logger = logging.getLogger(__name__)


class ModuleAgentState(TypedDict):
    """Состояние агента для создания модулей"""

    generation_context: Context
    audience_description: str  # Описание целевой аудитории курса
    learning_objectives: list[str]  # Цели обучения курса
    rank: str
    module_description: str  # Описание модуля из структуры курса
    module_structure: NotRequired[ModuleStructure]  # Структура/сценарий модуля
    incomplete: NotRequired[bool]
    module: NotRequired[Module]  # Сгенерированный модуль


class ModuleAgent:
    def __init__(
        self,
        module_repo: Callable[
            [AsyncSession],
            ModuleRepository,
        ],
        lesson_agent: CompiledStateGraph[LessonAgentState, Any],
        max_parallel: int = 4,
    ):
        self._module_repo = module_repo
        self._lesson_agent = lesson_agent
        # self.semaphore = Semaphore(1)
        self.semaphore = Semaphore(max_parallel)

    async def plan_module_structure(
        self,
        state: ModuleAgentState,
    ) -> dict[str, ModuleStructure | Module]:
        """Планирование структуры модуля"""

        module_structure_planner = LLMTextService(
            client=course_client,
            system_prompt=MODULE_STRUCTURE_PROMPT,
            output_strategy=ToolOutputStrategy(ModuleStructure),
        )
        prompt_template = MODULE_STRUCTURE_REQUEST.format(
            audience=state["audience_description"],
            objectives=", ".join(state["learning_objectives"]),
            description=state["module_description"],
        )
        logger.info(
            "Planning module structure by description: '%s ...'",
            state["module_description"][:100],
        )
        result = await module_structure_planner.invoke(
            messages=[{"role": "user", "content": prompt_template}],
        )

        logger.info(
            "Module structure is done, start filling `title`, `description`, `learning_objectives`"
        )
        if result.output is None:
            raise RuntimeError(
                f"Module planner returned no structured output: "
                f"course_version_id_id={state['generation_context'].course_version_id}, rank={state['rank']}"
            )

        module = Module(
            course_version_id=state["generation_context"].course_version_id,
            title=result.output.title,
            description=result.output.description,
            learning_objectives=result.output.learning_objectives,
            rank=state["rank"],
        )
        return {
            "module_structure": result.output,
            "module": module,
        }

    async def save_module(self, state: ModuleAgentState) -> None:
        module = state["module"]  # pyright: ignore[reportTypedDictNotRequiredAccess]

        async with session_factory() as session:
            repo = self._module_repo(session)

            try:
                if await repo.exists(module.id):
                    logger.info("Module %s already exists", module.id)
                    return

                await repo.create(module)
                await session.commit()
                logger.info("Module %s saved", module.id)
            except Exception:
                await session.rollback()
                raise

    async def build_lesson(
        self,
        rank: str,
        lesson_description: str,
        generation_context: Context,
        module_id: UUID,
        audience_description: str,
        learning_objectives: list[str],
    ) -> tuple[Lesson, bool]:
        lesson_thread_id = (
            f"course:{generation_context.course_version_id}:module:{module_id}:lesson:{rank}"
        )

        async with self.semaphore:
            result = await invoke_or_resume(
                self._lesson_agent,
                required_keys=("lesson",),
                input_data={
                    "generation_context": generation_context,
                    "module_id": module_id,
                    "audience_description": audience_description,
                    "learning_objectives": learning_objectives,
                    "rank": rank,
                    "lesson_description": lesson_description,
                },
                config=RunnableConfig(
                    configurable={
                        "thread_id": lesson_thread_id,
                    }
                ),
            )

            return result["lesson"], result.get("incomplete", False)

    async def generate_lessons(
        self,
        state: ModuleAgentState,
    ) -> dict[str, Module | bool]:
        """Генерация уроков по структуре модуля"""

        module_structure, module = state["module_structure"], state["module"]  # type: ignore
        start_time = time.monotonic()
        total_lessons = len(module_structure.lessons_descriptions)
        ranks = generate_ranks(total_lessons)
        logger.info("Start generate %s lessons ...", total_lessons)
        async with TaskGroup() as tg:
            tasks = [
                tg.create_task(
                    self.build_lesson(
                        rank=rank,
                        lesson_description=description,
                        generation_context=state["generation_context"],
                        module_id=module.id,
                        audience_description=state["audience_description"],
                        learning_objectives=module_structure.learning_objectives,
                    )
                )
                for description, rank in zip(
                    module_structure.lessons_descriptions, ranks, strict=True
                )
            ]

        results = [task.result() for task in tasks]
        module.extend_lessons([lesson for lesson, _ in results])
        incomplete = any(partial for _, partial in results)
        logger.info(
            "Generated %s/%s lessons in %.2fs, incomplete=%s",
            len(results),
            total_lessons,
            time.monotonic() - start_time,
            incomplete,
        )
        return {"module": module, "incomplete": incomplete}


def build_module_graph(
    agent: ModuleAgent,
    checkpointer: AsyncPostgresSaver,
) -> CompiledStateGraph[ModuleAgentState]:
    graph = StateGraph(ModuleAgentState)

    graph.add_node(
        "plan_module_structure",
        typed_node(ModuleAgentState, agent.plan_module_structure),
    )
    graph.add_node(
        "save_module",
        typed_node(ModuleAgentState, agent.save_module),
    )
    graph.add_node(
        "generate_lessons",
        typed_node(ModuleAgentState, agent.generate_lessons),
    )

    graph.add_edge(START, "plan_module_structure")
    graph.add_edge("plan_module_structure", "save_module")
    graph.add_edge("save_module", "generate_lessons")
    graph.add_edge("generate_lessons", END)

    return graph.compile(checkpointer=checkpointer)
