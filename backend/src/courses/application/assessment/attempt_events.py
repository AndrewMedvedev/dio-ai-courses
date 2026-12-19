from ddf.domain.exceptions import InvalidStateError

from src.courses.domain.assessment.entities import AssignmentAttempt
from src.courses.domain.assessment.enums import AttemptStatus
from src.courses.domain.assessment.events import AttemptSubmitted


def require_matching_submitted_attempt(
    event: AttemptSubmitted,
    attempt: AssignmentAttempt,
) -> None:
    if attempt.is_deleted:
        raise InvalidStateError("Удалённую попытку нельзя обработать")
    if (
        attempt.id != event.attempt_id
        or attempt.assignment_id != event.assignment_id
        or attempt.version_id != event.version_id
        or attempt.member_id != event.member_id
    ):
        raise InvalidStateError("Событие не соответствует сохранённой попытке")
    if attempt.status != AttemptStatus.SUBMITTED:
        raise InvalidStateError("Попытка не соответствует событию сдачи")
