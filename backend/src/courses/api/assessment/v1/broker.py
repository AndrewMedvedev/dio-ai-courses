from ddf.application.utils import NotFoundError, get_or_raise_not_found
from ddf.domain.exceptions import InvalidStateError
from faststream.rabbit import RabbitQueue
from pydantic import TypeAdapter

from src.core.rabbit import broker, events_exchange, router
from src.courses.ai.external_agents.assignmenter import evaluate
from src.courses.api.dependencies.assessment.evaluation import register_lesson_progress_update
from src.courses.api.dependencies.repos import (
    AssignmentRepoDep,
    AttemptRepoDep,
    CourseRepoDep,
    CourseVersionRepoDep,
    EvaluationRepoDep,
    MemberRepoDep,
    VersionRepoDep,
)
from src.courses.application.assessment.dtos.answer import SubmitAnswers
from src.courses.application.assessment.dtos.version import (
    CreateAssignmentContent,
    VersionRules,
)
from src.courses.application.catalog.enums import AssignmentPolicy
from src.courses.domain.assessment.entities import Assignment, AssignmentEvaluation
from src.courses.domain.assessment.enums import AttemptStatus, EvaluationStatus, ExaminerType
from src.courses.domain.assessment.events import (
    AttemptReadyForTeacher,
    AttemptSubmitted,
)
from src.courses.domain.enrollment.entities import Member
from src.shared.dependencies.database import EventDispatcherDep
from src.shared.utils.time import current_datetime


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
    course_repo: CourseRepoDep,
    program_repo: CourseVersionRepoDep,
    transaction: EventDispatcherDep,
    assignment_repo: AssignmentRepoDep,
) -> None:
    version = await version_repo.read_with_assignment_id(
        event.assignment_id,
        event.version_id,
    )
    if version is None:
        raise NotFoundError("Assignment version for submitted attempt not found")
    member = await get_or_raise_not_found(member_repo.read, event.member_id, Member)
    assignment = await get_or_raise_not_found(
        assignment_repo.read, event.assignment_id, Assignment
    )
    program = await program_repo.read(assignment.course_version_id)
    if (
        member.course_version_id is None
        or assignment.course_version_id != member.course_version_id
        or program is None
        or program.course_id != member.course_id
    ):
        raise NotFoundError("Attempt assignment does not belong to the student's pinned program")
    settings = await course_repo.read_assignment_settings_for_version(assignment.course_version_id)
    if settings is None:
        raise NotFoundError("Assignment settings for the attempt program not found")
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
        attempt = await attempt_repo.read_for_lock(event.attempt_id)
        if attempt is None or attempt.is_deleted:
            raise NotFoundError("Попытка не найдена")

        if attempt.status != AttemptStatus.SUBMITTED:
            raise InvalidStateError("Попытка не соответствует событию сдачи")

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
