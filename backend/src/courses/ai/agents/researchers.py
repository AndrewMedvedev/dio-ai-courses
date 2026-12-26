from typing import Any

import logging

from src.courses.ai.middlewares.tool_limit import ToolCallLimitMiddleware
from src.courses.ai.prompts.generation.research import (
    DOCUMENT_RESEARCH_REQUEST,
    EXTERNAL_RESEARCHER_PROMPT,
    INNER_RESEARCHER_PROMPT,
    LESSON_RESEARCH_COORDINATOR_PROMPT,
    LESSON_RESEARCH_REQUEST,
    FindInformation,
    ResearchInput,
    ResearchPlan,
    ResearchResult,
)
from src.courses.ai.prompts.models import LessonStructure
from src.courses.ai.research.planning import build_research
from src.courses.ai.research.session import ResearchSession
from src.courses.ai.schemas.contexts import Context
from src.courses.ai.tools import (
    browse_page,
    get_outline,
    list_documents,
    read_blocks,
    search_documents,
    web_search,
)
from src.courses.ai.tools.rag import knowledge_search, save_web_facts
from src.courses.infra.services import course_client
from src.llm_service import LLMTextResponse, LLMTextService, StateRuntime, tool
from src.llm_service.output import ToolOutputStrategy

logger = logging.getLogger(__name__)


@tool(name="call_inner_researcher_agent", description="Сначала проверь материалы курса.")
async def call_inner_researcher_agent(
    runtime: StateRuntime[Context, ResearchSession],
    schema: ResearchInput,
) -> dict[str, Any]:
    session = runtime.state
    task = session.lesson_task or schema.task
    session.external_task = None
    session.select_questions([])
    limits = ToolCallLimitMiddleware(
        {
            "knowledge_search": 3,
            "list_documents": 3,
            "get_outline": 4,
            "read_blocks": 5,
            "search_documents": 4,
        }
    )
    agent = LLMTextService(
        client=course_client,
        system_prompt=INNER_RESEARCHER_PROMPT,
        tools={
            "search_documents": search_documents,
            "read_blocks": read_blocks,
            "get_outline": get_outline,
            "list_documents": list_documents,
            "knowledge_search": knowledge_search,
        },
        runtime=runtime,
        middlewares=[limits],
        output_strategy=ToolOutputStrategy(ResearchResult),
    )
    result: LLMTextResponse[ResearchResult] = await agent.invoke(
        messages=[
            {
                "role": "user",
                "content": session.research_task(task),
            }
        ],
    )
    if result.output is None:
        return {
            "error": "missing_research_result",
            "message": "Внутренний исследователь не вернул результат. Не запускай внешний поиск.",
        }

    accepted = session.accept_result(result.output)
    if (
        accepted.status == "not_found"
        and session.documents_searched
        and not accepted.limitations
        and not limits.had_error_or_limit
        and not session.facts
    ):
        session.external_task = task
    return accepted.model_dump(mode="json", exclude_none=True)


@tool(
    name="call_external_researcher_agent",
    description=(
        "Ищи в интернете только после not_found без фактов и ошибок. Вызывай без аргументов: {}."
    ),
)
async def call_external_researcher_agent(
    runtime: StateRuntime[Context, ResearchSession],
) -> dict[str, Any]:
    task = runtime.state.external_task
    if task is None:
        return {
            "error": "external_search_unavailable",
            "message": (
                "Внешний поиск доступен один раз после not_found без фактов и ошибок. "
                "Используй результат внутреннего поиска."
            ),
        }
    runtime.state.external_task = None
    evidence_session = runtime.state.for_external_search([])

    agent = LLMTextService(
        client=course_client,
        system_prompt=EXTERNAL_RESEARCHER_PROMPT,
        tools={
            "web_search": web_search,
            "browse_page": browse_page,
        },
        runtime=StateRuntime(
            context=runtime.context,
            state=evidence_session,
        ),
        middlewares=[
            ToolCallLimitMiddleware(
                {
                    "web_search": 4,
                    "browse_page": 5,
                }
            )
        ],
        output_strategy=ToolOutputStrategy(ResearchResult),
    )
    result: LLMTextResponse[ResearchResult] = await agent.invoke(
        messages=[
            {
                "role": "user",
                "content": evidence_session.research_task(task),
            }
        ],
    )
    if result.output is None:
        return {
            "error": "missing_research_result",
            "message": "Веб-исследователь не вернул результат. Это не означает, что сведений нет.",
        }

    accepted = evidence_session.accept_result(result.output)

    await save_web_facts(runtime.context, accepted.facts.values())
    return accepted.model_dump(mode="json", exclude_none=True)


async def research_lesson(
    context: Context,
    lesson: LessonStructure,
    *,
    audience: str,
    description: str,
    course_objectives: list[str],
) -> FindInformation:
    task = DOCUMENT_RESEARCH_REQUEST.format(
        title=lesson.title,
        audience=audience,
        description=description,
        objectives="; ".join(lesson.learning_objectives),
    )

    session = ResearchSession(questions=lesson.research_questions, lesson_task=task)

    agent = LLMTextService(
        client=course_client,
        system_prompt=LESSON_RESEARCH_COORDINATOR_PROMPT,
        tools={
            "call_inner_researcher_agent": call_inner_researcher_agent,
            "call_external_researcher_agent": call_external_researcher_agent,
        },
        runtime=StateRuntime(context=context, state=session),
        middlewares=[
            ToolCallLimitMiddleware(
                {"call_inner_researcher_agent": 1, "call_external_researcher_agent": 1}
            ),
        ],
        output_strategy=ToolOutputStrategy(ResearchPlan),
    )

    prompt = LESSON_RESEARCH_REQUEST.format(
        task=task,
        course_objectives="; ".join(course_objectives),
        lesson=lesson.model_dump_json(exclude={"title", "learning_objectives"}),
    )
    result: LLMTextResponse[ResearchPlan] = await agent.invoke(
        messages=[{"role": "user", "content": prompt}]
    )
    if result.output is None:
        raise RuntimeError("Координатор не вернул план исследования")

    return build_research(lesson, session, result.output)
