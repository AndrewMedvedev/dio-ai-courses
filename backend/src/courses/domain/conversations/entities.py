from dataclasses import dataclass, field
from uuid import UUID

from ddf.domain.models import Entity


@dataclass(kw_only=True, slots=True)
class Chat(Entity):
    user_id: UUID
    course_version_id: UUID
    messages: list[dict] = field(default_factory=list)

    def replace_messages(self, messages: list[dict]) -> None:
        self.messages = messages.copy()
