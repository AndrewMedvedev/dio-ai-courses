# pyright: reportArgumentType=false, reportAttributeAccessIssue=false

from src.courses.domain.conversations.entities import Chat
from src.shared.infra.database.mappers import ModelMapper

from .models import ChatOrm


class ChatMapper(ModelMapper[Chat, ChatOrm]):
    @staticmethod
    def from_model(model: ChatOrm) -> Chat:

        return Chat(
            id=model.id,
            created_at=model.created_at,
            updated_at=model.updated_at,
            user_id=model.user_id,
            course_id=model.course_id,
            messages=model.messages,
        )

    @staticmethod
    def to_model(entity: Chat) -> ChatOrm:

        return ChatOrm(
            id=entity.id,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            user_id=entity.user_id,
            course_id=entity.course_id,
            messages=entity.messages,
        )
