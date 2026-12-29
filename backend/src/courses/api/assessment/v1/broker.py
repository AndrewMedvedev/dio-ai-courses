import logging

from ddf.application.events import EventEnvelope
from ddf.application.utils import NotFoundError, get_or_raise_not_found
from faststream.rabbit import RabbitQueue
from pydantic import TypeAdapter

from src.core.rabbit import broker, events_exchange, router
from src.courses.ai.external_agents.assignmenter import evaluate
from src.courses.api.dependencies.assessment.evaluation import register_lesson_progress_update
from src.courses.api.dependencies.repos import (
    AssignmentRepoDep,
    AttemptRepoDep,
    CourseVersionRepoDep,
    EvaluationRepoDep,
    MemberRepoDep,
    VersionRepoDep,
)
from src.courses.application.assessment.attempt_events import require_matching_submitted_attempt
from src.courses.application.assessment.dtos.answer import SubmitAnswers
from src.courses.application.assessment.dtos.version import (
    CreateAssignmentContent,
    VersionRules,
)
from src.courses.application.catalog.dtos.settings import AssignmentSettingsDTO
from src.courses.application.catalog.enums import AssignmentPolicy
from src.courses.domain.assessment.entities import Assignment, AssignmentEvaluation
from src.courses.domain.assessment.enums import EvaluationStatus, ExaminerType
from src.courses.domain.assessment.events import (
    AttemptReadyForTeacher,
    AttemptSubmitted,
)
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.domain.enrollment.entities import Member
from src.courses.domain.enrollment.vo import MemberRole
from src.shared.dependencies.database import EventDispatcherDep
from src.shared.utils.time import current_datetime

logger = logging.getLogger(__name__)


async def _process_attempt_submitted(
    event: AttemptSubmitted,
    attempt_repo: AttemptRepoDep,
    version_repo: VersionRepoDep,
    evaluation_repo: EvaluationRepoDep,
    member_repo: MemberRepoDep,
    program_repo: CourseVersionRepoDep,
    transaction: EventDispatcherDep,
    assignment_repo: AssignmentRepoDep,
) -> None:
    attempt = await attempt_repo.read(event.attempt_id)
    if attempt is None:
        raise NotFoundError("Попытка не найдена")
    require_matching_submitted_attempt(event, attempt)

    assignment = await get_or_raise_not_found(
        assignment_repo.read,
        attempt.assignment_id,
        Assignment,
    )
    if assignment.is_deleted or assignment.id != event.assignment_id:
        raise NotFoundError("Задание попытки не найдено")
    version = await version_repo.read_with_assignment_id(
        attempt.assignment_id,
        attempt.version_id,
    )
    if version is None or version.assignment_id != assignment.id:
        raise NotFoundError("Assignment version for submitted attempt not found")
    member = await get_or_raise_not_found(member_repo.read, attempt.member_id, Member)
    ownership = await assignment_repo.read_course_ownership(assignment.id)
    if (
        ownership is None
        or member.is_deleted
        or member.role is not MemberRole.MEMBER
        or ownership[0] != member.course_id
        or ownership[2] != member.course_version_id
    ):
        raise NotFoundError("Attempt assignment does not belong to the member's pinned program")
    program = await program_repo.read_with_course_id(member.course_id, ownership[2])
    if program is None or program.status not in {
        CourseVersionStatus.PUBLISHED,
        CourseVersionStatus.ARCHIVED,
    }:
        raise NotFoundError("Assignment program not available")
    settings = AssignmentSettingsDTO.model_validate(program.assignment_settings)
    policy = settings.evaluation_policy
    logger.info(
        "Attempt evaluation policy selected: attempt_id=%s course_version_id=%s policy=%s",
        attempt.id,
        ownership[2],
        policy.value,
    )

    if policy == AssignmentPolicy.TEACHER_ONLY:
        logger.info(
            "AI evaluation skipped: teacher-only policy, attempt_id=%s",
            attempt.id,
        )

        ready_for_teacher = AttemptReadyForTeacher(
            attempt_id=event.attempt_id,
            assignment_id=event.assignment_id,
            version_id=event.version_id,
            member_id=event.member_id,
        )
        await broker.publish(
            ready_for_teacher,
            exchange=events_exchange,
            routing_key=ready_for_teacher.event_type,
        )
        return
    if policy in {AssignmentPolicy.AI_ONLY, AssignmentPolicy.HYBRID}:
        existing_ai_evaluation = await evaluation_repo.find_completed(
            attempt.id,
            ExaminerType.AI,
        )
        if existing_ai_evaluation:
            logger.info(
                "AI evaluation skipped: completed evaluation already exists, attempt_id=%s",
                attempt.id,
            )
            return

        logger.info(
            "Starting AI evaluation: attempt_id=%s course_version_id=%s policy=%s",
            attempt.id,
            ownership[2],
            policy.value,
        )

        review = await evaluate(
            content=TypeAdapter(CreateAssignmentContent).validate_python(version.content),
            answers=TypeAdapter(SubmitAnswers).validate_python(attempt.answers),
            rules=VersionRules.model_validate(version.rules),
        )
        evaluation = AssignmentEvaluation(
            examiner_id=None,
            examiner_type=ExaminerType.AI,
            attempt_id=attempt.id,
            result=review.result,
            score=review.score,
            feedback=review.feedback,
            completed_at=current_datetime(),
            status=EvaluationStatus.COMPLETED,
        )

        if policy == AssignmentPolicy.HYBRID:
            evaluation.register_ai_evaluation_created(attempt)
        await register_lesson_progress_update(
            evaluation=evaluation,
            assignment_id=attempt.assignment_id,
            member_id=attempt.member_id,
            assignment_repo=assignment_repo,
        )
        await evaluation_repo.create(evaluation)
        await transaction(evaluation)
        logger.info(
            "AI evaluation saved: attempt_id=%s evaluation_id=%s result=%s score=%s",
            attempt.id,
            evaluation.id,
            evaluation.result.value,
            evaluation.score,
        )


@router.subscriber(
    queue=RabbitQueue(
        "courses.assessment.route_submitted_attempt",
        durable=True,
        routing_key=f"{AttemptSubmitted.event_type}.v1",
    ),
    exchange=events_exchange,
)
async def on_attempt_submitted(
    envelope: EventEnvelope,
    attempt_repo: AttemptRepoDep,
    version_repo: VersionRepoDep,
    evaluation_repo: EvaluationRepoDep,
    member_repo: MemberRepoDep,
    program_repo: CourseVersionRepoDep,
    transaction: EventDispatcherDep,
    assignment_repo: AssignmentRepoDep,
) -> None:
    logger.info(
        "Received event: event_id=%s event_type=%s producer=%s",
        envelope.event_id,
        envelope.event_type,
        envelope.producer,
    )

    try:
        if envelope.event_type != AttemptSubmitted.event_type or envelope.version != 1:
            raise ValueError(f"Unexpected event: {envelope.event_type}.v{envelope.version}")

        event = TypeAdapter(AttemptSubmitted).validate_python(
            {
                **envelope.payload,
                "event_id": envelope.event_id,
                "occurred_on": envelope.occurred_on,
                "version": envelope.version,
            }
        )

        logger.info(
            "Received submitted attempt: attempt_id=%s assignment_id=%s member_id=%s",
            event.attempt_id,
            event.assignment_id,
            event.member_id,
        )

        await _process_attempt_submitted(
            event=event,
            attempt_repo=attempt_repo,
            version_repo=version_repo,
            evaluation_repo=evaluation_repo,
            member_repo=member_repo,
            program_repo=program_repo,
            transaction=transaction,
            assignment_repo=assignment_repo,
        )
    except Exception:
        logger.exception(
            "Failed to process submitted attempt event: event_id=%s",
            envelope.event_id,
        )
        raise
