from __future__ import annotations

from typing import Any

from uuid import UUID

from ddf.infra.database.sqlalchemy.base import Base, EntityMixin
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column


class ChatOrm(Base, EntityMixin):
    __tablename__ = "chats"

    user_id: Mapped[UUID]
    course_version_id: Mapped[UUID]
    messages: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
