from ddf.application.exceptions import NotFoundError
from faststream.rabbit import RabbitQueue

from src.core.rabbit import events_exchange, router
from src.courses.api.dependencies.repos import (
    LessonProgressRepoDep,
)
from src.courses.domain.learning.events import (
    LessonProgressUpdated,
)
from src.shared.dependencies.database import DBSession


@router.subscriber(
    queue=RabbitQueue(
        "learning_progress_updated",
        durable=True,
        routing_key=LessonProgressUpdated.event_type,
    ),
    exchange=events_exchange,
)
async def on_lesson_progress_updated(
    event: LessonProgressUpdated,
    repo: LessonProgressRepoDep,
    session: DBSession,
) -> None:
    progress = await repo.read_with_lesson_and_member(event.lesson_id, event.member_id)
    if progress is None:
        raise NotFoundError(
            f"Lesson progress not found: lesson_id={event.lesson_id}, member_id={event.member_id}"
        )

    progress.mark_assessment(**event.progress)
    await repo.update(progress)
    await session.commit()
