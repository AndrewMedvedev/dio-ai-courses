from typing import Annotated

from ddf.application.events import EventDispatcher
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_db

from .events import EventPublisherDep

DBSession = Annotated[AsyncSession, Depends(get_db)]


def get_event_dispatcher(db: DBSession, publisher: EventPublisherDep) -> EventDispatcher:
    return EventDispatcher(uow=db, evnt_publisher=publisher)


EventDispatcherDep = Annotated[EventDispatcher, Depends(get_event_dispatcher)]
