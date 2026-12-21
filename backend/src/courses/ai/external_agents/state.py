from uuid import UUID

from pydantic import BaseModel, Field


class State(BaseModel):
    chat_id: UUID = Field(description="Текущий чат агента.")
