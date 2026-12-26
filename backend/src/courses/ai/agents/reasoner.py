from typing import Any

import logging

from src.courses.ai.agents.researchers import (
    call_external_researcher_agent,
    call_inner_researcher_agent,
)
from src.courses.ai.middlewares import ToolCallLimitMiddleware
from src.courses.ai.prompts.generation.planning import (
    CRITIC_PROMPT,
    REASONER_PROMPT,
    CritiqueInput,
    CritiqueResult,
)
from src.courses.ai.research.session import ResearchSession
from src.courses.ai.schemas.contexts import Context
from src.courses.infra.services import course_client
from src.llm_service import LLMTextResponse, LLMTextService, Runtime, StateRuntime, tool
from src.llm_service.output import ToolOutputStrategy

logger = logging.getLogger(__name__)


@tool(name="call_critique_agent", description="Проверить черновик плана курса")
async def call_critique_agent(runtime: Runtime[Context], schema: CritiqueInput) -> dict[str, Any]:
    logger.info("Call critique agent")
    critic_agent = LLMTextService(
        client=course_client,
        system_prompt=CRITIC_PROMPT.format(prompt=runtime.context.prompt),
        output_strategy=ToolOutputStrategy(CritiqueResult),
    )
    result: LLMTextResponse[CritiqueResult] = await critic_agent.invoke(
        messages=[{"role": "user", "content": schema.draft}]
    )
    if result.output is None:
        raise ValueError("Критик не вернул результат проверки")
    return result.output.model_dump(mode="json")


def reasoner_agent(runtime: Runtime[Context]) -> LLMTextService:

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
                    "call_inner_researcher_agent": 1,
                    "call_external_researcher_agent": 1,
                    "call_critique_agent": 2,
                }
            ),
        ],
        runtime=StateRuntime(context=runtime.context, state=ResearchSession()),
    )
