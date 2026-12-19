import logging

from src.courses.ai.middlewares.compress_tools import ToolOutputCompressionMiddleware
from src.courses.ai.middlewares.tool_limit import ToolCallLimitMiddleware
from src.courses.ai.prompts.generation.planning import CRITIC_PROMPT, REASONER_PROMPT
from src.courses.ai.prompts.generation.research import (
    EXTERNAL_RESEARCHER_PROMPT,
    INNER_RESEARCHER_PROMPT,
    ResearchInput,
    ResearchResult,
)
from src.courses.ai.schemas.contexts import Context
from src.courses.ai.tools import (
    browse_page,
    get_outline,
    list_documents,
    read_blocks,
    save_knowledge,
    search_documents,
    web_search,
)
from src.courses.ai.tools.rag import knowledge_search
from src.courses.infra.services import course_client
from src.llm_service import LLMTextResponse, LLMTextService, Runtime, tool
from src.llm_service.output import ToolOutputStrategy

logger = logging.getLogger(__name__)


@tool(name="call_critique_agent", description="Вызвать агента критика")
async def call_critique_agent(runtime: Runtime[Context, None]) -> dict:
    logger.info("Call critique agent")
    prompt = runtime.context.prompt
    critic_agent = LLMTextService(
        client=course_client,
        system_prompt=CRITIC_PROMPT.format(prompt=prompt),
    )
    result = await critic_agent.invoke(messages=runtime.messages)
    return {"role": "assistant", "content": result.raw_text}


def format_research_result(
    research: ResearchResult,
    *,
    research_name: str,
) -> str:
    facts_content = "\n\n".join(
        (
            f"Утверждение: {fact.claim}\n"
            f"Подтверждение: {fact.evidence}\n"
            f"Название источника: {fact.source_title} {fact.source_ref or ''}\n"
            f"Организация-издатель: "
            f"{fact.source_organization or 'не указана'}\n"
            f"URL источника: {fact.source_url or 'не указан'}\n"
            f"Дата публикации/обновления: "
            f"{fact.date_publication.isoformat() if fact.date_publication else 'не установлена'}"
        )
        for fact in research.facts
    )

    result_header = (
        f"Исследование: {research_name}\n"
        f"status={research.status}\n"
        f"facts_count={len(research.facts)}"
    )

    if research.status == "found":
        summary = "Поиск завершён, подтверждённые факты найдены."
    elif research.status == "not_found":
        summary = "Поиск завершён, подтверждённые факты не найдены."
    else:
        summary = (
            "Поиск завершён частично из-за ошибки, недоступности источников "
            "или лимита инструментов. Результат нельзя считать not_found."
        )

    sections = [result_header, summary]

    if research.missing_information:
        sections.append("Не подтверждено:\n" + "\n".join(research.missing_information))
    if research.limitations:
        sections.append("Ограничения поиска:\n" + "\n".join(research.limitations))
    if research.candidate_urls:
        sections.append("Ссылки для проверки, не факты:\n" + "\n".join(research.candidate_urls))
    if facts_content:
        sections.append(f"Факты:\n{facts_content}")

    return "\n\n".join(sections)


@tool(name="call_inner_researcher_agent", description="Вызвать агента внутреннего исследователя")
async def call_inner_researcher_agent(
    runtime: Runtime[Context, None],
    schema: ResearchInput,
) -> dict[str, str]:
    logger.info("Call inner researcher agent")
    researcher_agent = LLMTextService(
        client=course_client,
        system_prompt=INNER_RESEARCHER_PROMPT,
        tools={
            "knowledge_search": knowledge_search,
            "list_documents": list_documents,
            "get_outline": get_outline,
            "read_blocks": read_blocks,
            "search_documents": search_documents,
        },
        runtime=Runtime(context=runtime.context, state=None),
        middlewares=[
            ToolOutputCompressionMiddleware(),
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
        messages=[{"role": "user", "content": schema.task}],
    )
    if result.output is None:
        raise ValueError
    content = format_research_result(
        result.output,
        research_name="Внутреннее исследование",
    )

    return {"role": "assistant", "content": content}


@tool(name="call_external_researcher_agent", description="Вызвать агента внешнего исследователя")
async def call_external_researcher_agent(
    runtime: Runtime[Context, None],
    schema: ResearchInput,
) -> dict[str, str]:
    logger.info("Call researcher agent")
    researcher_agent = LLMTextService(
        client=course_client,
        system_prompt=EXTERNAL_RESEARCHER_PROMPT,
        tools={
            "web_search": web_search,
            "browse_page": browse_page,
            "save_knowledge": save_knowledge,
        },
        runtime=Runtime(context=runtime.context, state=runtime.state),
        middlewares=[
            ToolCallLimitMiddleware(
                tool_limits={
                    "web_search": 4,
                    "browse_page": 5,
                    "save_knowledge": 4,
                }
            ),
        ],
        output_strategy=ToolOutputStrategy(ResearchResult),
    )
    result: LLMTextResponse[ResearchResult] = await researcher_agent.invoke(
        messages=[{"role": "user", "content": schema.task}],
    )
    if result.output is None:
        raise ValueError
    content = format_research_result(
        result.output,
        research_name="Внешнее исследование",
    )

    return {"role": "assistant", "content": content}


def reasoner_agent(runtime: Runtime[Context, None]) -> LLMTextService:
    return LLMTextService(
        client=course_client,
        system_prompt=REASONER_PROMPT.format(prompt=runtime.context.prompt),
        tools={
            "call_inner_researcher_agent": call_inner_researcher_agent,
            "call_external_researcher_agent": call_external_researcher_agent,
            "call_critique_agent": call_critique_agent,
        },
        middlewares=[
            ToolCallLimitMiddleware(
                tool_limits={
                    "call_inner_researcher_agent": 2,
                    "call_external_researcher_agent": 2,
                    "call_critique_agent": 3,
                }
            ),
        ],
        runtime=runtime,
    )
