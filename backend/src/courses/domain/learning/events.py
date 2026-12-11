from typing import ClassVar, TypedDict

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from src.shared.domain.events import Event


class LessonProgressUpdate(TypedDict, total=False):
    practice_completed_at: datetime | None
    test_completed_at: datetime | None


@dataclass(frozen=True, kw_only=True)
class LessonProgressUpdated(Event):
    event_type: ClassVar[str] = "courses.lesson.progress.updated"
    user_id: UUID
    lesson_id: UUID
    progress: LessonProgressUpdate
