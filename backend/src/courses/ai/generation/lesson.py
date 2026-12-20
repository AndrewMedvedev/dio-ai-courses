from typing import NotRequired, TypedDict

import logging
import time
from asyncio import Semaphore, TaskGroup
from collections.abc import Callable
from uuid import UUID

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import session_factory
from src.courses.ai.agents.reasoner import (
    call_external_researcher_agent,
    call_inner_researcher_agent,
)
from src.courses.ai.agents.theorist import call_theory_agent
from src.courses.ai.middlewares import ToolCallLimitMiddleware
from src.courses.ai.prompts.generation.content_blocks import CONTENT_BLOCK_REQUEST
from src.courses.ai.prompts.generation.research import (
    LESSON_RESEARCH_COORDINATOR_PROMPT,
    LESSON_RESEARCH_REQUEST,
    FindInformation,
    KnowledgeBlock,
)
from src.courses.ai.prompts.generation.structure import (
    LESSON_STRUCTURE_PROMPT,
    LESSON_STRUCTURE_REQUEST,
)
from src.courses.ai.prompts.models import LessonStructure
from src.courses.ai.schemas.contexts import Context
from src.courses.ai.serialization import typed_node
from src.courses.application.catalog.dtos import AnyContentBlock
from src.courses.application.catalog.repos import LessonRepository
from src.courses.domain.catalog.entities import Lesson
from src.courses.domain.catalog.enums import ContentType
from src.courses.infra.services import course_client
from src.llm_service import LLMTextResponse, LLMTextService
from src.llm_service.output import ToolOutputStrategy
from src.llm_service.schemas import Runtime

logger = logging.getLogger(__name__)


class LessonAgentState(TypedDict):
    """Состояние агента для создания модулей"""

    generation_context: Context
    module_id: UUID
    audience_description: str  # Описание целевой аудитории курса
    learning_objectives: list[str]  # Цели обучения курса
    rank: str
    lesson_description: str  # Описание урока из структуры модуля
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
        # self.semaphore = Semaphore(2)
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
        lesson_structure = LessonStructure.model_validate(
            state["lesson_structure"]  # pyright: ignore[reportTypedDictNotRequiredAccess]
        )

        course_context = {
            "audience_description": state["audience_description"],
            "course_learning_objectives": state["learning_objectives"],
            "original_lesson_description": state["lesson_description"],
        }

        lesson_context = {
            "title": lesson_structure.title,
            "description": lesson_structure.description,
            "learning_objectives": lesson_structure.learning_objectives,
            "estimated_time_minutes": lesson_structure.estimated_time_minutes,
        }

        content_plan = [
            {
                "content_type": specification.content_type.value,
                "prompt": specification.prompt,
            }
            for specification in lesson_structure.content_plan
        ]

        research_prompt = LESSON_RESEARCH_REQUEST.format(
            course_context=course_context,
            lesson=lesson_context,
            content_plan=content_plan,
        )

        searcher = LLMTextService(
            client=course_client,
            system_prompt=LESSON_RESEARCH_COORDINATOR_PROMPT,
            tools={
                "call_inner_researcher_agent": call_inner_researcher_agent,
                "call_external_researcher_agent": call_external_researcher_agent,
            },
            runtime=Runtime(
                context=state["generation_context"],
                state=None,
            ),
            middlewares=[
                ToolCallLimitMiddleware(
                    tool_limits={
                        "call_inner_researcher_agent": 1,
                        "call_external_researcher_agent": 1,
                    }
                ),
            ],
            output_strategy=ToolOutputStrategy(FindInformation),
        )

        result: LLMTextResponse[FindInformation] = await searcher.invoke(
            messages=[
                {
                    "role": "user",
                    "content": research_prompt,
                }
            ],
        )
        if result.output is None:
            raise RuntimeError(
                f"Research coordinator returned no structured output: "
                f"module_id={state['module_id']}, rank={state['rank']}"
            )

        return {"find_information": result.output}

    async def build_content_block(
        self,
        order: int,
        generation_context: Context,
        content_type: ContentType,
        knowledge: KnowledgeBlock,
    ) -> tuple[int, AnyContentBlock]:

        async with self.semaphore:
            start_time = time.monotonic()
            logger.info(
                "Generating content block %s of type `%s`",
                order,
                content_type.value,
            )

            facts = "\n\n".join(
                (
                    f"- Факт: {fact.claim}\n"
                    f"  Подтверждение: {fact.evidence}\n"
                    f"  Источник: {fact.source_title}"
                    + (f"\n  ID блока: {fact.source_ref}" if fact.source_ref else "")
                    + (f"\n  URL: {fact.source_url}" if fact.source_url else "")
                )
                for fact in knowledge.facts
            )
            gaps = "\n".join(f"- {gap}" for gap in knowledge.missing_information)
            source_urls = tuple(
                dict.fromkeys(fact.source_url for fact in knowledge.facts if fact.source_url)
            )

            prompt_template = CONTENT_BLOCK_REQUEST.format(
                task=knowledge.generation_task,
                facts=facts
                or (
                    "Подтверждённых материалов нет. "
                    "Допускаются общие объяснения и условные учебные примеры. "
                    "Не выдавай неподтверждённые предметные сведения, "
                    "нормативные требования и особенности конкретных "
                    "программных продуктов за установленные факты."
                ),
                gaps=gaps or "Пробелы не указаны.",
                urls="\n".join(source_urls) or "Нет разрешённых URL.",
            )

            content_block = await call_theory_agent(
                context=generation_context,
                content_type=content_type,
                prompt=prompt_template,
                source_urls=source_urls,
            )
            logger.info(
                "Generated content block %s of type `%s` in %.2f seconds",
                order,
                content_type.value,
                time.monotonic() - start_time,
            )
            return order, content_block

    async def generate_content_blocks(
        self,
        state: LessonAgentState,
    ) -> dict[str, Lesson]:
        """Сопоставляет план с исследованием и генерирует блоки."""

        lesson_structure, lesson = (
            state["lesson_structure"],  # pyright: ignore[reportTypedDictNotRequiredAccess]
            state["lesson"],  # pyright: ignore[reportTypedDictNotRequiredAccess]
        )

        research = state.get("find_information")
        packets = FindInformation.model_validate(research).knowledge_of_blocks if research else []
        logger.info("Generating %s content blocks", len(lesson_structure.content_plan))
        if len(packets) != len(lesson_structure.content_plan):
            logger.warning(
                "Research packet count mismatch: module_id=%s rank=%s expected=%s actual=%s",
                state["module_id"],
                state["rank"],
                len(lesson_structure.content_plan),
                len(packets),
            )
            packets = []

        async with TaskGroup() as tg:
            tasks = []
            for index, specification in enumerate(lesson_structure.content_plan):
                knowledge = packets[index] if packets else None
                if knowledge is None:
                    knowledge = KnowledgeBlock(
                        generation_task=specification.prompt,
                        facts=[],
                        missing_information=[],
                    )

                task = tg.create_task(
                    self.build_content_block(
                        order=index + 1,
                        generation_context=state["generation_context"],
                        content_type=specification.content_type,
                        knowledge=knowledge,
                    )
                )
                tasks.append(task)

        for _, content in sorted(task.result() for task in tasks):
            lesson.append_content_block(content.model_dump(mode="json"))

        return {"lesson": lesson}

    async def save_lesson(self, state: LessonAgentState) -> None:
        from src.courses.infra.catalog.tasks import index_lesson

        lesson = state["lesson"]  # pyright: ignore[reportTypedDictNotRequiredAccess]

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
