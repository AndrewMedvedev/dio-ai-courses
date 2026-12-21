from typing import Any

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.ai.memory import RECALL_TOOL
from src.courses.application.conversations.dtos import ChatDTO
from src.courses.application.conversations.repos import ChatRepository
from src.courses.domain.conversations.entities import Chat
from src.llm_service import LLMServiceProtocol, LLMTextResponse, Messages

from .base_checkpointer import BaseSqlCheckpointer


class ChatCheckpointerMiddleware(BaseSqlCheckpointer[Chat, ChatDTO]):
    def __init__(self, repo: ChatRepository, session: AsyncSession) -> None:
        super().__init__(repo=repo, session=session)
        self.pending: list[dict[str, Any]] = []
        self.model_input: list[dict[str, Any]] | None = None

    async def before_agent(
        self, service: LLMServiceProtocol, messages: Messages
    ) -> list[dict[str, Any]]:
        runtime = service.runtime
        if runtime is None or runtime.state is None:
            raise ValueError("Для сохранения истории необходим контекст чата")
        if isinstance(messages, str):
            messages = [{"role": "user", "content": messages}]

        self.model_input = None
        self.chat_id = runtime.state.chat_id
        self.user_id = runtime.context.user_id
        self.course_version_id = runtime.context.course_version_id
        chat = await self._load_chat()
        if chat is None:
            chat = Chat(
                id=self.chat_id,
                user_id=self.user_id,
                course_version_id=self.course_version_id,
                messages=messages,
            )
            await self._create(chat)
            self.pending = []
        else:
            self.pending = messages
        return chat.messages + self.pending

    async def _load_chat(self) -> Chat | None:
        return await self._read(
            chat_id=self.chat_id, user_id=self.user_id, course_version_id=self.course_version_id
        )

    async def before_model(self, _service: LLMServiceProtocol, messages: Messages) -> Messages:
        # После суммаризации граница нового хода не совпадает с длиной истории в БД.
        if self.model_input is None and isinstance(messages, list):
            self.model_input = messages
        return messages

    def _reply(self, response: LLMTextResponse) -> list[dict[str, Any]]:
        if isinstance(response.output, BaseModel):
            return [{"role": "assistant", "content": response.output.model_dump_json()}]

        prefix = self.model_input or []
        if response.messages[: len(prefix)] != prefix:
            # Не сохраняем неизвестный префикс: в нём могут быть временные материалы.
            if isinstance(response.raw_text, str):
                return [{"role": "assistant", "content": response.raw_text}]
            return []

        new = response.messages[len(prefix) :]
        recalls = {m["call_id"] for m in new if m.get("name") == RECALL_TOOL}
        return [m for m in new if m.get("call_id") not in recalls]

    async def after_agent[T: BaseModel](self, _service: LLMServiceProtocol, response: T) -> T:
        chat = await self._load_chat()
        if chat is None:
            return response
        reply = self._reply(response) if isinstance(response, LLMTextResponse) else []
        if self.pending or reply:
            chat.replace_messages([*chat.messages, *self.pending, *reply])
            await self._update(chat)
        return response
