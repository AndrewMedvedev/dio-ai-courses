# pyright: reportReturnType=false
from typing import Any, NotRequired, TypedDict

import logging
import time
from asyncio import Semaphore
from asyncio.taskgroups import TaskGroup

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.ai.agents.reasoner import reasoner_agent
from src.courses.ai.generation.module import ModuleAgentState
from src.courses.ai.helper import invoke_or_resume
from src.courses.ai.prompts.generation.structure import COURSE_STRUCTURE_PROMPT
from src.courses.ai.prompts.models import CourseStructure
from src.courses.ai.schemas.contexts import Context
from src.courses.ai.serialization import typed_node
from src.courses.application.catalog.dtos.settings import AssignmentSettingsDTO, CourseSettingsDTO
from src.courses.application.catalog.repos import (
    CourseRepository,
    CourseVersionRepository,
)
from src.courses.domain.catalog.entities import (
    Course,
    CourseVersion,
    Module,
)
from src.courses.domain.catalog.enums import (
    CourseVersionStatus,
)
from src.courses.domain.catalog.ranking import (
    generate_ranks,
)
from src.courses.infra.services import course_client
from src.llm_service import LLMTextService, Runtime
from src.llm_service.output import ToolOutputStrategy

logger = logging.getLogger(__name__)


class CourseAgentState(TypedDict):
    generation_context: Context
    thinks: NotRequired[str]  # Мысли - план reasoning агента
    course_structure: NotRequired[CourseStructure]  # Сгенерированная структура курса
    course: NotRequired[Course]  # Готовый курс
    incomplete: NotRequired[bool]
    version: NotRequired[CourseVersion]  # Готовая версия курса


class CourseAgent:
    def __init__(
        self,
        session: AsyncSession,
        course_repo: CourseRepository,
        version_repo: CourseVersionRepository,
        module_agent: CompiledStateGraph[ModuleAgentState, Any],
        max_parallel: int = 3,
    ):
        self._session = session
        self._course_repo = course_repo
        self._version_repo = version_repo
        self._module_agent = module_agent
        # self.semaphore = Semaphore(1)
        self.semaphore = Semaphore(max_parallel)

    async def reasoning(
        self,
        state: CourseAgentState,
    ) -> dict[str, str]:
        """Размышление над запросом преподавателя"""
        if state.get("thinks") is not None:
            return {"thinks": state.get("thinks", "")}
        start_time = time.monotonic()
        logger.info("Course generator in reasoning state ...")

        agent = reasoner_agent(
            runtime=Runtime(
                context=state["generation_context"],
            )
        )
        result = await agent.invoke(
            messages=[{"role": "user", "content": state["generation_context"].prompt}]
        )
        elapsed_time = time.monotonic() - start_time
        logger.info("Reasoning finished, time spent %s seconds", round(elapsed_time, 2))
        return {"thinks": result.raw_text}

    async def plan_course_structure(
        self,
        state: CourseAgentState,
    ) -> dict[str, CourseStructure | Course | CourseVersion]:
        """Планирование структуры курса используя информацию, полученную в ходе размышлений"""

        logger.info(
            "Planning course structure using thinks: '%s ...'", state.get("thinks", "")[:150]
        )

        agent = LLMTextService(
            client=course_client,
            system_prompt=COURSE_STRUCTURE_PROMPT,
            output_strategy=ToolOutputStrategy(CourseStructure),
        )
        result = await agent.invoke(
            messages=[{"role": "user", "content": state.get("thinks", "")}],
        )
        if result.output is None:
            raise RuntimeError(
                f"Course planner returned no structured output: "
                f"course_version_id={state['generation_context'].course_version_id}"
            )

        course = Course(
            creator_id=state["generation_context"].user_id,
            organization_id=state["generation_context"].organization_id,
        )
        version = CourseVersion(
            id=state["generation_context"].course_version_id,
            course_id=course.id,
            difficulty=result.output.difficulty,
            status=CourseVersionStatus.IN_GENERATION,
            version=1,
            title=result.output.title,
            description=result.output.description,
            learning_objectives=result.output.learning_objectives,
            tags=result.output.tags,
            course_settings=CourseSettingsDTO().model_dump(mode="json"),
            assignment_settings=AssignmentSettingsDTO().model_dump(mode="json"),
        )

        logger.info("Added `title`, `description` and `learning_objectives` in course")
        return {
            "course_structure": result.output,
            "course": course,
            "version": version,
        }

    async def save_course(self, state: CourseAgentState) -> None:
        course, version = state["course"], state["version"]  # type: ignore

        try:
            existing_version = await self._version_repo.read(version.id)

            if existing_version is not None:
                if existing_version.course_id != course.id:
                    raise RuntimeError(
                        f"Course version {version.id} belongs to "
                        f"another course: {existing_version.course_id}"
                    )
                await self._session.commit()
                logger.info("Course version %s already exists", version.id)
                return

            if not await self._course_repo.exists(course.id):
                await self._course_repo.create(course)

            await self._version_repo.create(version)
            await self._session.commit()

            logger.info("Course version %s saved", version.id)

        except Exception:
            await self._session.rollback()
            raise

    async def build_module(
        self,
        generation_context: Context,
        rank: str,
        module_description: str,
        audience_description: str,
        learning_objectives: list[str],
    ) -> tuple[Module, bool]:
        module_thread_id = f"course:{generation_context.course_version_id}:module:{rank}"

        logger.info(
            "Generating module with rank %s",
            rank,
        )

        async with self.semaphore:
            result = await invoke_or_resume(
                self._module_agent,
                required_keys=("module",),
                input_data={
                    "generation_context": generation_context,
                    "audience_description": audience_description,
                    "learning_objectives": learning_objectives,
                    "rank": rank,
                    "module_description": module_description,
                },
                config=RunnableConfig(
                    configurable={
                        "thread_id": module_thread_id,
                    }
                ),
            )

            return result["module"], result.get("incomplete", False)

    async def generate_modules(
        self,
        state: CourseAgentState,
    ) -> dict[str, CourseVersion | bool]:

        course_structure, version = state["course_structure"], state["version"]  # pyright: ignore[reportTypedDictNotRequiredAccess]

        descriptions = course_structure.module_descriptions
        ranks = generate_ranks(len(descriptions))

        async with TaskGroup() as tg:
            tasks = [
                tg.create_task(
                    self.build_module(
                        generation_context=state["generation_context"],
                        rank=rank,
                        module_description=description,
                        audience_description=course_structure.audience_description,
                        learning_objectives=course_structure.learning_objectives,
                    )
                )
                for description, rank in zip(descriptions, ranks, strict=True)
            ]

        results = [task.result() for task in tasks]
        version.extend_modules([module for module, _ in results])
        return {"version": version, "incomplete": any(partial for _, partial in results)}

    async def update_course(
        self,
        state: CourseAgentState,
    ) -> dict[str, CourseVersion]:
        version = state["version"]  # pyright: ignore[reportTypedDictNotRequiredAccess]

        try:
            current = await self._version_repo.read(version.id)

            if current is None:
                raise RuntimeError(f"Course version {version.id} not found")

            if current.status != CourseVersionStatus.DRAFT:
                current.change_status(CourseVersionStatus.DRAFT)
                await self._version_repo.update(current)

            await self._session.commit()

            if version.status != CourseVersionStatus.DRAFT:
                version.change_status(CourseVersionStatus.DRAFT)

            logger.info("Course version %s finalized", version.id)

            return {"version": version}

        except Exception:
            await self._session.rollback()
            raise


def build_course_graph(
    agent: CourseAgent,
    checkpointer: AsyncPostgresSaver,
) -> CompiledStateGraph[CourseAgentState]:

    graph = StateGraph(CourseAgentState)

    graph.add_node(
        "reasoning",
        typed_node(CourseAgentState, agent.reasoning),
    )
    graph.add_node(
        "plan_course_structure",
        typed_node(CourseAgentState, agent.plan_course_structure),
    )
    graph.add_node(
        "save_course",
        typed_node(CourseAgentState, agent.save_course),
    )
    graph.add_node(
        "generate_modules",
        typed_node(CourseAgentState, agent.generate_modules),
    )
    graph.add_node(
        "update_course",
        typed_node(CourseAgentState, agent.update_course),
    )
    graph.add_edge(START, "reasoning")
    graph.add_edge("reasoning", "plan_course_structure")
    graph.add_edge("plan_course_structure", "save_course")
    graph.add_edge("save_course", "generate_modules")
    graph.add_edge("generate_modules", "update_course")
    graph.add_edge("update_course", END)

    return graph.compile(checkpointer=checkpointer)
