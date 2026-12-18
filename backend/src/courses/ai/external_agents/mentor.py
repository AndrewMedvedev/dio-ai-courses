# pyright: reportOptionalMemberAccess=false, reportReturnType=false

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.ai.external_agents.state import State
from src.courses.ai.middlewares import ChatCheckpointerMiddleware, SummarizationMiddleware
from src.courses.ai.prompts.mentor import MENTOR_PROMPT
from src.courses.ai.prompts.summarize import PROMPT_SUMMARIZE_CHAT
from src.courses.ai.schemas.contexts import Context
from src.courses.application.catalog.repos import CourseRepository
from src.courses.application.conversations.dtos import ChatDTO
from src.courses.application.conversations.repos import (
    ChatRepository,
)
from src.courses.application.knowledge.repos import VectorRepository
from src.courses.infra.services import course_client
from src.iam.application.dtos import Identity
from src.iam.domain.exceptions import PermissionDeniedError
from src.llm_service import LLMTextService, Runtime
from src.shared.domain.exceptions import ForbiddenError

logger = logging.getLogger(__name__)


class MentorAgent:
    def __init__(
        self,
        repo: ChatRepository,
        session: AsyncSession,
        course_repo: CourseRepository,
        vector_repo: VectorRepository,
        identity: Identity,
    ):
        self._repo = repo
        self._session = session
        self._course_repo = course_repo
        self._vector_repo = vector_repo
        self._identity = identity

    async def call_agent(self, chat: ChatDTO, context: Context) -> str:
        if (context.user_id, context.organization_id) != (
            self._identity.id,
            self._identity.organization_id,
        ):
            raise PermissionDeniedError
        settings = await self._course_repo.read_course_settings(context.course_id)
        if not settings.mentor_enabled:
            raise ForbiddenError("AI mentor is disabled for this course")
        found_data = await self._vector_repo.read(
            query=str(chat.content), metadata_filters={"course_id": str(context.course_id)}
        )
        messages = [
            {"role": "user", "content": f"Найденная информация {found_data}"},
            {"role": "user", "content": chat.content},
        ]

        agent = LLMTextService(
            client=course_client,
            system_prompt=MENTOR_PROMPT,
            middlewares=[
                ChatCheckpointerMiddleware(repo=self._repo, session=self._session),
                SummarizationMiddleware(
                    system_prompt=PROMPT_SUMMARIZE_CHAT,
                    number_of_tokens=70_000,
                ),
            ],
            runtime=Runtime(context=context, state=State(chat_id=chat.chat_id)),
        )
        result = await agent.invoke(messages=messages)

        return result.raw_text
