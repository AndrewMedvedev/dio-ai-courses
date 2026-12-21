# pyright: reportOptionalMemberAccess=false, reportReturnType=false

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.ai.external_agents.state import State
from src.courses.ai.middlewares import (
    ChatCheckpointerMiddleware,
    MemoryMiddleware,
    SummarizationMiddleware,
)
from src.courses.ai.prompts.mentor import MENTOR_PROMPT
from src.courses.ai.prompts.summarize import PROMPT_SUMMARIZE_CHAT
from src.courses.ai.schemas.contexts import Context
from src.courses.application.conversations.dtos import ChatDTO
from src.courses.application.conversations.repos import (
    ChatRepository,
)
from src.courses.application.knowledge.repos.vector import VectorRepository, VectorSearchHit
from src.courses.infra.services import course_client
from src.iam.application.dtos import Identity
from src.iam.domain.exceptions import PermissionDeniedError
from src.llm_service import LLMTextService, Runtime

logger = logging.getLogger(__name__)


def _format_search_results(hits: list[VectorSearchHit]) -> list[str]:
    results: list[str] = []
    for hit in hits:
        payload = hit.payload
        category = payload.get("category")
        if category == "web_research":
            claim = payload.get("claim")
            evidence = payload.get("evidence")
            if not claim or not evidence:
                continue

            body = f"Утверждение: {claim}\nПодтверждение: {evidence}"
            title = payload.get("source_title") or "Не указан"
        else:
            text = payload.get("text")
            if not isinstance(text, str) or not text.strip():
                continue

            body = f"Фрагмент:\n{text}"
            title = payload.get("source") or payload.get("source_title") or "Не указан"

        url = payload.get("source_url")
        results.append(
            f"{body}\nИсточник: {title}\n"
            f"URL: {url or 'не указан'}\n"
            f"Категория: {category or 'не указана'}\n"
            f"Релевантность: {hit.relevance}"
        )
    return results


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
            query=str(chat.content),
            metadata_filters={"course_version_id": str(context.course_version_id)},
        )
        found_data = "\n\n".join(dict.fromkeys(_format_search_results(hits)))
        messages = [{"role": "user", "content": chat.content}]

        agent = LLMTextService(
            client=course_client,
            system_prompt=MENTOR_PROMPT,
            middlewares=[
                ChatCheckpointerMiddleware(repo=self._repo, session=self._session),
                MemoryMiddleware(context=f"Найденная информация:\n{found_data}"),
                SummarizationMiddleware(
                    system_prompt=PROMPT_SUMMARIZE_CHAT,
                    number_of_tokens=70_000,
                ),
            ],
            runtime=Runtime(context=context, state=State(chat_id=chat.chat_id)),
        )
        result = await agent.invoke(messages=messages)

        return result.raw_text
