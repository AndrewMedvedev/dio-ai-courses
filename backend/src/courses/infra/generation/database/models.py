from __future__ import annotations

from uuid import UUID

from ddf.infra.database.sqlalchemy.base import Base, EntityMixin
from sqlalchemy.orm import Mapped, mapped_column


class GenerationSessionOrm(Base, EntityMixin):
    __tablename__ = "generation_sessions"

    creator_id: Mapped[UUID]
    status: Mapped[str]
    generation_key: Mapped[str] = mapped_column(
        unique=True,
        index=True,
    )
