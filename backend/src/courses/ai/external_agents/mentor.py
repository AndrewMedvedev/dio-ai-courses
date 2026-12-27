# pyright: reportOptionalMemberAccess=false, reportReturnType=false

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.ai.external_agents.state import State
from src.courses.ai.middlewares import (
    ChatCheckpointerMiddleware,
    SummarizationMiddleware,
)
from src.courses.ai.prompts.mentor import MENTOR_PROMPT
from src.courses.ai.prompts.summarize import PROMPT_SUMMARIZE_CHAT
from src.courses.ai.schemas.contexts import Context
from src.courses.application.conversations.dtos import ChatDTO
from src.courses.application.conversations.repos import (
    ChatRepository,
)
from src.courses.application.knowledge.repos.vector import VectorRepository
from src.courses.infra.services import course_client
from src.iam.application.dtos import Identity
from src.iam.domain.exceptions import PermissionDeniedError
from src.llm_service import LLMTextService, StateRuntime

logger = logging.getLogger(__name__)


class MentorAgent:
    def __init__(
        self,
        repo: ChatRepository,
        session: AsyncSession,
        vector_repo: VectorRepository,
        identity: Identity,
    ):
        self._repo = repo
        self._session = session
        self._vector_repo = vector_repo
        self._identity = identity

    async def call_agent(self, chat: ChatDTO, context: Context) -> str:
        if (context.user_id, context.organization_id) != (
            self._identity.id,
            self._identity.organization_id,
        ):
            raise PermissionDeniedError

        hits = await self._vector_repo.search(
            query=chat.content,
            limit=5,
            metadata_filters={
                "course_version_id": str(context.course_version_id),
            },
        )
        knowledge = [
            f"Источник: {hit.payload.get('source', 'Материал курса')}\n{hit.payload['text']}"
            for hit in hits
            if isinstance(hit.payload.get("text"), str) and hit.payload["text"].strip()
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
            runtime=StateRuntime(context=context, state=State(chat_id=chat.chat_id)),
        )
        result = await agent.invoke(
            messages=[
                {
                    "role": "user",
                    "content": chat.content
                    + ("\n\nНайденная информация:\n" + "\n\n---\n\n".join(knowledge)),
                }
            ]
        )

        return result.raw_text
