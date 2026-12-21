from typing import NotRequired, TypedDict

import logging
from asyncio import Semaphore
from collections.abc import Callable
from uuid import UUID

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import session_factory
from src.courses.ai.agents.researchers import research_lesson
from src.courses.ai.generation.content_blocks import generate_lesson_content
from src.courses.ai.prompts.generation.research import FindInformation
from src.courses.ai.prompts.generation.structure import (
    LESSON_STRUCTURE_PROMPT,
    LESSON_STRUCTURE_REQUEST,
)
from src.courses.ai.prompts.models import LessonStructure
from src.courses.ai.schemas.contexts import Context
from src.courses.ai.serialization import typed_node
from src.courses.application.catalog.repos import LessonRepository
from src.courses.domain.catalog.entities import Lesson
from src.courses.infra.services import course_client
from src.llm_service import LLMTextResponse, LLMTextService
from src.llm_service.output import ToolOutputStrategy

logger = logging.getLogger(__name__)


class LessonAgentState(TypedDict):
    """Состояние агента для создания урока"""

    generation_context: Context
    module_id: UUID
    audience_description: str  # Описание целевой аудитории курса
    learning_objectives: list[str]  # Цели обучения курса
    rank: str
    lesson_description: str  # Описание урока из структуры модуля
    incomplete: NotRequired[bool]
    find_information: NotRequired[FindInformation]
    lesson_structure: NotRequired[LessonStructure]  # Структура/сценарий урока
    lesson: NotRequired[Lesson]  # Сгенерированный урок


class LessonAgent:
    def __init__(
        self,
        lesson_repo: Callable[
            [AsyncSession],
            LessonRepository,
        ],
        max_parallel: int = 4,
    ) -> None:
        self._lesson_repo = lesson_repo
        self.semaphore = Semaphore(max_parallel)

    async def plan_lesson_structure(
        self,
        state: LessonAgentState,
    ) -> dict[str, LessonStructure | Lesson]:
        """Планирование структуры урока"""
        lesson_structure_planner = LLMTextService(
            client=course_client,
            system_prompt=LESSON_STRUCTURE_PROMPT,
            output_strategy=ToolOutputStrategy(LessonStructure),
        )

        prompt_template = LESSON_STRUCTURE_REQUEST.format(
            audience=state["audience_description"],
            objectives=", ".join(state["learning_objectives"]),
            description=state["lesson_description"],
        )
        logger.info(
            "Planning lesson structure by description: '%s ...'",
            state["lesson_description"][:100],
        )
        result: LLMTextResponse[LessonStructure] = await lesson_structure_planner.invoke(
            messages=[{"role": "user", "content": prompt_template}],
        )

        logger.info(
            "Lesson structure is done, start filling `title`, `description`, `learning_objectives`"
        )
        if result.output is None:
            raise RuntimeError(
                f"Lesson planner returned no structured output: "
                f"module_id={state['module_id']}, rank={state['rank']}"
            )

        lesson = Lesson(
            module_id=state["module_id"],
            title=result.output.title,
            description=result.output.description,
            rank=state["rank"],
            learning_objectives=result.output.learning_objectives,
            estimated_time_minutes=(result.output.estimated_time_minutes),
        )

        return {
            "lesson_structure": result.output,
            "lesson": lesson,
        }

    async def find_information(
        self,
        state: LessonAgentState,
    ) -> dict[str, FindInformation]:
        lesson_structure = state.get("lesson_structure")
        research = await research_lesson(
            state["generation_context"],
            lesson_structure,  # pyright: ignore[reportArgumentType]
            audience=state["audience_description"],
            description=state["lesson_description"],
            course_objectives=state["learning_objectives"],
        )
        logger.info(
            "Lesson %s: research=%s, facts=%s, missing=%s",
            state["rank"],
            research.status,
            len(research.facts),
            research.plan.unresolved_questions,
        )
        return {"find_information": research}

    async def generate_content_blocks(self, state: LessonAgentState) -> dict[str, Lesson | bool]:
        structure, lesson, research = (
            state["lesson_structure"],  # pyright: ignore[reportTypedDictNotRequiredAccess]
            state["lesson"],  # pyright: ignore[reportTypedDictNotRequiredAccess]
            state["find_information"],  # pyright: ignore[reportTypedDictNotRequiredAccess]
        )

        blocks = await generate_lesson_content(
            context=state["generation_context"],
            structure=structure,
            research=research,
            audience=state["audience_description"],
            semaphore=self.semaphore,
        )
        lesson.content_blocks = [blocks[index] for index in sorted(blocks)]

        incomplete = research.status != "complete" or len(blocks) != len(structure.content_plan)
        if incomplete:
            outcomes = [
                block.learning_outcome
                for block in research.plan.knowledge_of_blocks
                if block.block_id in blocks and block.question_ids and block.learning_outcome
            ]
            if outcomes:
                lesson.learning_objectives = list(dict.fromkeys(outcomes))
                lesson.description = "; ".join(lesson.learning_objectives)
        return {"lesson": lesson, "incomplete": incomplete}

    async def save_lesson(self, state: LessonAgentState) -> None:
        from src.courses.infra.catalog.tasks import index_lesson

        lesson = state.get("lesson")
        if lesson is None:
            raise RuntimeError("Не завершено планирование урока")

        async with session_factory() as session:
            repo = self._lesson_repo(session)

            try:
                if await repo.exists(lesson.id):
                    logger.info("Lesson %s already exists", lesson.id)
                else:
                    await repo.create(lesson)
                    await session.commit()
                    logger.info("Lesson %s saved", lesson.id)
            except Exception:
                await session.rollback()
                raise

        if state.get("incomplete") or not lesson.content_blocks:
            return
        await index_lesson.kiq(  # pyright: ignore[reportCallIssue]
            course_version_id=state["generation_context"].course_version_id,
            lesson_id=lesson.id,
        )


def build_lesson_graph(
    agent: LessonAgent,
    checkpointer: AsyncPostgresSaver,
) -> CompiledStateGraph[LessonAgentState]:

    graph = StateGraph(LessonAgentState)

    graph.add_node(
        "plan_lesson_structure",
        typed_node(LessonAgentState, agent.plan_lesson_structure),
    )
    graph.add_node(
        "find_information",
        typed_node(LessonAgentState, agent.find_information),
    )
    graph.add_node(
        "generate_content_blocks",
        typed_node(LessonAgentState, agent.generate_content_blocks),
    )
    graph.add_node(
        "save_lesson",
        typed_node(LessonAgentState, agent.save_lesson),
    )
    graph.add_edge(START, "plan_lesson_structure")
    graph.add_edge("plan_lesson_structure", "find_information")
    graph.add_edge("find_information", "generate_content_blocks")
    graph.add_edge("generate_content_blocks", "save_lesson")
    graph.add_edge("save_lesson", END)

    return graph.compile(checkpointer=checkpointer)
