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
from src.shared.dependencies import DBSession
from src.shared.dependencies.database import EventDispatcherDep
from src.shared.utils.time import current_datetime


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
    attempt = await attempt_repo.read_for_lock(event.attempt_id)
    if attempt is None:
        raise NotFoundError("Попытка не найдена")
    require_matching_submitted_attempt(event, attempt)

    assignment = await get_or_raise_not_found(
        assignment_repo.read, attempt.assignment_id, Assignment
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
        or member.role is not MemberRole.STUDENT
        or ownership[0] != member.course_id
        or ownership[2] != member.course_version_id
    ):
        raise NotFoundError("Attempt assignment does not belong to the student's pinned program")
    program = await program_repo.read_with_course_id(member.course_id, ownership[2])
    if program is None or program.status not in {
        CourseVersionStatus.PUBLISHED,
        CourseVersionStatus.ARCHIVED,
    }:
        raise NotFoundError("Assignment program not available")
    settings = AssignmentSettingsDTO.model_validate(program.assignment_settings)
    policy = settings.evaluation_policy

    if policy == AssignmentPolicy.TEACHER_ONLY:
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
            return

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


@router.subscriber(
    queue=RabbitQueue(
        "courses.assessment.route_submitted_attempt",
        durable=True,
        routing_key=AttemptSubmitted.event_type,
    ),
    exchange=events_exchange,
)
async def on_attempt_submitted(
    event: AttemptSubmitted,
    attempt_repo: AttemptRepoDep,
    version_repo: VersionRepoDep,
    evaluation_repo: EvaluationRepoDep,
    member_repo: MemberRepoDep,
    program_repo: CourseVersionRepoDep,
    transaction: EventDispatcherDep,
    assignment_repo: AssignmentRepoDep,
    session: DBSession,
) -> None:
    try:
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
    except BaseException:
        await session.rollback()
        raise
