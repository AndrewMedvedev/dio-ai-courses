from typing import Any

from src.courses.ai.middlewares.memory import MemoryMiddleware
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
    ResearchToolResult,
)
from src.courses.ai.prompts.models import LessonStructure
from src.courses.ai.research.planning import build_research, correction_prompt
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
from src.llm_service import LLMTextResponse, LLMTextService, Runtime, tool
from src.llm_service.output import ToolOutputStrategy


@tool(name="call_inner_researcher_agent", description="Вызвать агента внутреннего исследователя")
async def call_inner_researcher_agent(
    runtime: Runtime[Context, ResearchSession],
    schema: ResearchInput,
) -> dict[str, Any]:
    session = runtime.state or ResearchSession()
    session.select_questions(schema.question_ids)
    if session.questions and not session.assigned:
        return {"missing_question_ids": session.missing, "facts": {}}
    result = await research_documents(runtime.context, session, schema.task)
    return result.model_dump(mode="json", exclude_none=True)


async def research_documents(
    context: Context, session: ResearchSession, task: str
) -> ResearchToolResult:
    researcher_agent = LLMTextService(
        client=course_client,
        system_prompt=INNER_RESEARCHER_PROMPT,
        tools={
            "search_documents": search_documents,
            "read_blocks": read_blocks,
            "get_outline": get_outline,
            "list_documents": list_documents,
            "knowledge_search": knowledge_search,
        },
        runtime=Runtime(context=context, state=session),
        middlewares=[
            MemoryMiddleware(),
            ToolCallLimitMiddleware(
                tool_limits={
                    "knowledge_search": 3,
                    "list_documents": 3,
                    "get_outline": 4,
                    "read_blocks": 5,
                    "search_documents": 4,
                },
                show_remaining=True,
            ),
        ],
        output_strategy=ToolOutputStrategy(ResearchResult),
    )
    result: LLMTextResponse[ResearchResult] = await researcher_agent.invoke(
        messages=[{"role": "user", "content": session.research_task(task)}],
    )
    if result.output is None:
        raise ValueError("Исследователь не вернул результат поиска")
    return session.accept_result(result.output)


@tool(name="call_external_researcher_agent", description="Вызвать агента внешнего исследователя")
async def call_external_researcher_agent(
    runtime: Runtime[Context, ResearchSession],
    schema: ResearchInput,
) -> dict[str, Any]:
    session = runtime.state or ResearchSession()
    evidence = session.for_external_search(schema.question_ids)
    if session.questions and (not session.documents_searched or not evidence.assigned):
        return {"missing_question_ids": session.missing, "facts": {}}
    researcher_agent = LLMTextService(
        client=course_client,
        system_prompt=EXTERNAL_RESEARCHER_PROMPT,
        tools={
            "web_search": web_search,
            "browse_page": browse_page,
        },
        runtime=Runtime(context=runtime.context, state=evidence),
        middlewares=[
            MemoryMiddleware(),
            ToolCallLimitMiddleware(
                tool_limits={
                    "web_search": 4,
                    "browse_page": 5,
                }
            ),
        ],
        output_strategy=ToolOutputStrategy(ResearchResult),
    )
    result: LLMTextResponse[ResearchResult] = await researcher_agent.invoke(
        messages=[{"role": "user", "content": evidence.research_task(schema.task)}],
    )
    if result.output is None:
        raise ValueError("Исследователь не вернул результат поиска")
    accepted = evidence.accept_result(result.output)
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
    session = ResearchSession(questions=lesson.research_questions)
    session.select_questions([])
    task = DOCUMENT_RESEARCH_REQUEST.format(
        title=lesson.title,
        audience=audience,
        description=description,
        objectives="; ".join(lesson.learning_objectives),
    )
    documents = await research_documents(context, session, task)
    tools = {}
    if session.missing:
        tools["call_inner_researcher_agent"] = call_inner_researcher_agent
        if session.documents_searched:
            tools["call_external_researcher_agent"] = call_external_researcher_agent

    coordinator = LLMTextService(
        client=course_client,
        system_prompt=LESSON_RESEARCH_COORDINATOR_PROMPT,
        tools=tools,
        max_parallel=1,
        runtime=Runtime(context=context, state=session),
        middlewares=[
            MemoryMiddleware(),
            ToolCallLimitMiddleware(tool_limits=dict.fromkeys(tools, 1)),
        ],
        output_strategy=ToolOutputStrategy(ResearchPlan),
    )
    prompt = LESSON_RESEARCH_REQUEST.format(
        task=task,
        course_objectives="; ".join(course_objectives),
        lesson=lesson.model_dump_json(exclude={"title", "learning_objectives"}),
        documents=documents.model_dump_json(exclude_none=True),
    )
    result = await coordinator.invoke(messages=[{"role": "user", "content": prompt}])
    if result.output is None:
        raise RuntimeError("Координатор не вернул план исследования")

    research = build_research(lesson, session, result.output)
    correction = correction_prompt(lesson, research)
    if not correction:
        return research

    planner = LLMTextService(
        client=course_client, output_strategy=ToolOutputStrategy(ResearchPlan)
    )
    retry = await planner.invoke(messages=[{"role": "user", "content": correction}])
    return build_research(lesson, session, result.output, retry.output)
