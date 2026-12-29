from datetime import datetime, timedelta
from uuid import UUID

from ddf.domain.exceptions import InvalidStateError
from pydantic import ValidationError

from src.courses.application.assessment.dtos.version import VersionRules
from src.courses.application.catalog.dtos.settings import AssignmentSettingsDTO
from src.courses.application.catalog.enums import AssignmentPolicy
from src.courses.domain.assessment.entities import AssignmentAttempt, AssignmentVersion
from src.courses.domain.assessment.enums import AssignmentType, AttemptStatus
from src.shared.domain.exceptions import InternalServerError


def build_attempt(
    version: AssignmentVersion,
    member_id: UUID,
    *,
    number: int,
    now: datetime,
) -> AssignmentAttempt:
    rules = read_attempt_rules(version)

    if not can_start_attempt(rules, now=now, number=number):
        raise InvalidStateError("No assignment is currently available for a new attempt")

    return AssignmentAttempt(
        assignment_id=version.assignment_id,
        version_id=version.id,
        member_id=member_id,
        attempt=number,
        status=AttemptStatus.IN_PROGRESS,
        expires_at=calculate_expires_at(rules, now=now),
    )


def require_assignment_type_enabled(
    settings: AssignmentSettingsDTO,
    assignment_type: AssignmentType,
) -> None:
    enabled = {
        AssignmentType.PRACTICE: settings.practice_enabled,
        AssignmentType.TEST: settings.tests_enabled,
    }
    if not enabled[assignment_type]:
        raise InvalidStateError("This assignment type is disabled for the course")


def should_generate_assignment(settings: AssignmentSettingsDTO, published_count: int) -> bool:
    return (
        settings.auto_generate_missing
        and settings.creation_policy in {AssignmentPolicy.AI_ONLY, AssignmentPolicy.HYBRID}
        and published_count < settings.pool_size
    )


def read_attempt_rules(version: AssignmentVersion) -> VersionRules:
    try:
        rules = VersionRules.model_validate(version.rules)
    except ValidationError:
        raise InternalServerError("Invalid assignment version rules") from None

    if (
        rules.available_from is not None
        and rules.due_at is not None
        and rules.available_from >= rules.due_at
    ):
        raise InternalServerError("Invalid assignment availability window")

    return rules


def can_start_attempt(
    rules: VersionRules,
    *,
    now: datetime,
    number: int,
) -> bool:
    return (
        (rules.available_from is None or now >= rules.available_from)
        and (rules.due_at is None or now < rules.due_at)
        and (rules.max_attempts is None or number <= rules.max_attempts)
    )


def calculate_expires_at(
    rules: VersionRules,
    *,
    now: datetime,
) -> datetime | None:
    if rules.time_limit_seconds is None:
        return rules.due_at

    try:
        expires_at = now + timedelta(seconds=rules.time_limit_seconds)
    except OverflowError:
        raise InternalServerError("Invalid assignment time limit") from None

    return min(expires_at, rules.due_at) if rules.due_at is not None else expires_at
