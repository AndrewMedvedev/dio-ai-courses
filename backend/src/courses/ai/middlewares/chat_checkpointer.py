# pyright: reportOptionalMemberAccess=false, reportOptionalSubscript=false, reportOptionalMemberAccess=false, reportArgumentType=false


from typing import Any

import logging

from ddf.domain.utils import apply_changes
from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.application.conversations.dtos import (
    ChatDTO as ChatSchema,
)
from src.courses.application.conversations.repos import (
    ChatRepository,
)
from src.courses.domain.conversations.entities import (
    Chat,
)
from src.llm_service import (
    LLMServiceProtocol,
    LLMTextResponse,
    Messages,
)

from .base_checkpointer import BaseSqlCheckpointer

logger = logging.getLogger(__name__)


class ChatCheckpointerMiddleware(BaseSqlCheckpointer[Chat, ChatSchema]):
    def __init__(
        self,
        repo: ChatRepository,
        session: AsyncSession,
    ) -> None:
        super().__init__(repo=repo, session=session)

    async def before_agent(
        self,
        service: LLMServiceProtocol,
        messages: Messages,
    ) -> list[dict[str, Any]]:
        """Достает историю чата перед циклом обработки запроса."""
        messages = (
            [{"role": "user", "content": messages}] if isinstance(messages, str) else messages
        )
        schema = Chat(
            id=service.runtime.state.chat_id,
            user_id=service.runtime.context.user_id,
            course_version_id=service.runtime.context.course_version_id,
            messages=messages,
        )
        data = await self._read(
            user_id=schema.user_id,
            course_version_id=schema.course_version_id,
            chat_id=service.runtime.state.chat_id,
        )
        if data is not None:
            return data.messages + messages
        await self._create(schema)
        return messages

    async def after_agent(
        self,
        service: LLMServiceProtocol,
        response: LLMTextResponse,
    ) -> LLMTextResponse:
        """
        Сохраняет историю только после полного завершения model/tool loop.
        """
        chat = await self._read(
            chat_id=service.runtime.state.chat_id,
            user_id=service.runtime.context.user_id,
            course_version_id=service.runtime.context.course_version_id,
        )
        if chat is not None:
            apply_changes(chat, messages=response.messages)
            await self._update(chat)

        return response
