from typing import Annotated, ClassVar

from dataclasses import dataclass
from uuid import UUID

from ddf.domain.events import PublicEvent
from typing_extensions import Doc


@dataclass(frozen=True, kw_only=True)
class AttemptSubmitted(PublicEvent):
    """Участник сдал попытку и передал ответы на проверку."""

    event_type: ClassVar[str] = "courses.assessment.attempt_submitted"

    attempt_id: Annotated[UUID, Doc("Идентификатор сданной попытки.")]
    assignment_id: Annotated[UUID, Doc("Идентификатор задания.")]
    version_id: Annotated[UUID, Doc("Версия задания, которую сдавал участник.")]
    member_id: Annotated[UUID, Doc("Участник курса, сдавший попытку.")]


@dataclass(frozen=True, kw_only=True)
class AttemptReadyForTeacher(PublicEvent):
    """Работу можно передать преподавателю для итоговой проверки."""

    event_type: ClassVar[str] = "courses.assessment.attempt_ready_for_teacher"

    attempt_id: UUID
    assignment_id: UUID
    version_id: UUID
    member_id: UUID
    ai_evaluation_id: UUID | None = None


@dataclass(frozen=True, kw_only=True)
class AiEvaluationCreated(PublicEvent):
    """ИИ завершил проверку попытки, создана оценка."""

    event_type: ClassVar[str] = "courses.assessment.ai_evaluation_created"

    evaluation_id: UUID
    attempt_id: UUID
    assignment_id: UUID
    version_id: UUID
    member_id: UUID
