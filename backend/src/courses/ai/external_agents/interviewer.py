# pyright: reportOptionalMemberAccess=false, reportReturnType=false

import logging
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.ai.middlewares import (
    ChatCheckpointerMiddleware,
    MemoryMiddleware,
    StopInterview,
    SummarizationMiddleware,
    ToolCallLimitMiddleware,
)
from src.courses.ai.prompts.summarize import PROMPT_SUMMARIZE_CHAT
from src.courses.ai.schemas.contexts import Context, GenerationToolState
from src.courses.ai.tools import get_outline, list_documents, read_blocks, search_documents
from src.courses.application.conversations.repos import (
    ChatRepository,
)
from src.courses.infra.services import course_client
from src.llm_service import LLMTextService, Runtime, StructuredTool

logger = logging.getLogger(__name__)


class InterviewerAgent:
    def __init__(
        self,
        session: AsyncSession,
        repo: ChatRepository,
        system_prompt: str,
        tools: dict[str, StructuredTool],
        tool_limits: dict[str, int],
    ):
        self._session = session
        self._repo = repo
        self._system_prompt = system_prompt
        self._tools = tools
        self._tool_limits = tool_limits

    async def call_agent(self, chat_id: UUID, context: Context) -> str:
        agent = LLMTextService(
            client=course_client,
            system_prompt=self._system_prompt,
            tools={
                **self._tools,
                "list_documents": list_documents,
                "get_outline": get_outline,
                "read_blocks": read_blocks,
                "search_documents": search_documents,
            },
            middlewares=[
                ChatCheckpointerMiddleware(repo=self._repo, session=self._session),
                MemoryMiddleware(),
                SummarizationMiddleware(
                    system_prompt=PROMPT_SUMMARIZE_CHAT,
                    number_of_tokens=70_000,
                ),
                ToolCallLimitMiddleware(
                    tool_limits={
                        **self._tool_limits,
                        "list_documents": 2,
                        "get_outline": 3,
                        "read_blocks": 3,
                        "search_documents": 2,
                    }
                ),
                StopInterview(),
            ],
            runtime=Runtime(
                context=context,
                state=GenerationToolState(
                    chat_id=chat_id,
                    db_session=self._session,
                    client=course_client,
                ),
            ),
        )
        result = await agent.invoke(messages=[{"role": "user", "content": context.prompt}])
        return result.raw_text
