from typing import Any, Protocol

from uuid import UUID

from ddf.application.repositories import Repository

from src.courses.domain.conversations.entities import Chat


class ChatRepository(Repository[Chat], Protocol):
    async def read(self, user_id: UUID, course_version_id: UUID, chat_id: UUID) -> Chat | None:
        """Получает чат по составному ключу пользователя, курса и диалога."""
