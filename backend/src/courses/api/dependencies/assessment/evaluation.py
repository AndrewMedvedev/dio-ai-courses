from typing import Annotated

from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page
from ddf.application.exceptions import AlreadyExistsError
from ddf.application.utils import NotFoundError, get_or_raise_not_found
from ddf.domain.exceptions import InvalidStateError
from fastapi import Depends

from src.courses.api.dependencies.assessment.attempt import GetMyAttemptDep
from src.courses.api.dependencies.repos import (
    AssignmentRepoDep,
    AttemptRepoDep,
    CourseRepoDep,
    CourseVersionRepoDep,
    EvaluationRepoDep,
    LessonRepoDep,
    MemberRepoDep,
    ModuleRepoDep,
    VersionRepoDep,
)
from src.courses.application.assessment.dtos.evaluation import (
    CreateEvaluationDTO,
    EvaluationResponse,
    UpdateEvaluationDTO,
)
from src.courses.application.assessment.dtos.version import VersionRules
from src.courses.application.assessment.repos.assignment import AssignmentRepository
from src.courses.application.assessment.repos.attempt import AttemptRepository
from src.courses.application.assessment.repos.version import VersionRepository
from src.courses.application.catalog.enums import AssignmentPolicy
from src.courses.domain.assessment.entities import (
    Assignment,
    AssignmentAttempt,
    AssignmentEvaluation,
)
from src.courses.domain.assessment.enums import (
    AssignmentType,
    AttemptStatus,
    EvaluationResult,
    EvaluationStatus,
    ExaminerType,
    UnitType,
)
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.domain.learning.events import LessonProgressUpdate, LessonProgressUpdated
from src.iam.dependencies import CurrentIdentity
from src.shared.dependencies import EventDispatcherDep
from src.shared.domain.exceptions import BadRequestError, ForbiddenError
from src.shared.utils.time import current_datetime


async def require_teacher_attempt_course(
    *,
    attempt_id: UUID,
    course_id: UUID,
    attempt_repo: AttemptRepository,
    assignment_repo: AssignmentRepository,
    version_repo: VersionRepository,
    program_repo: CourseVersionRepoDep,
    member_repo: MemberRepoDep,
    course_repo: CourseRepoDep,
    module_repo: ModuleRepoDep,
    lesson_repo: LessonRepoDep,
) -> tuple[AssignmentAttempt, Assignment, UUID]:
    attempt = await get_or_raise_not_found(attempt_repo.read, attempt_id, AssignmentAttempt)
    if attempt.is_deleted or attempt.id != attempt_id:
        raise NotFoundError("Attempt not found")
    assignment = await get_or_raise_not_found(
        assignment_repo.read, attempt.assignment_id, Assignment
    )
    if assignment.is_deleted or assignment.id != attempt.assignment_id:
        raise NotFoundError("Attempt not found")
    version = await version_repo.read_with_assignment_id(assignment.id, attempt.version_id)
    if (
        version is None
        or version.id != attempt.version_id
        or version.assignment_id != assignment.id
        or version.is_deleted
    ):
        raise NotFoundError("Attempt not found")
    program = await program_repo.read(assignment.course_version_id)
    unit_repo = {
        UnitType.COURSE: course_repo,
        UnitType.MODULE: module_repo,
        UnitType.LESSON: lesson_repo,
    }[assignment.unit_type]
    ownership = await unit_repo.read_course_ownership(assignment.unit_id)
    member = await member_repo.read(attempt.member_id)
    if (
        program is None
        or program.is_deleted
        or program.status not in {CourseVersionStatus.PUBLISHED, CourseVersionStatus.ARCHIVED}
        or program.id != assignment.course_version_id
        or program.course_id != course_id
        or ownership is None
        or ownership[0] != course_id
        or (assignment.unit_type is not UnitType.COURSE and ownership[2] != program.id)
        or (assignment.unit_type is UnitType.COURSE and assignment.unit_id != course_id)
        or member is None
        or member.is_deleted
        or member.id != attempt.member_id
        or member.role is not MemberRole.STUDENT
        or member.course_id != course_id
        or member.course_version_id != program.id
    ):
        raise NotFoundError("Attempt not found in the specified course")
    return attempt, assignment, member.id


async def read_evaluation(
    evaluation_id: UUID,
    uid: UUID,
    repo: EvaluationRepoDep,
    attempt_repo: AttemptRepoDep,
    assignment_repo: AssignmentRepoDep,
    version_repo: VersionRepoDep,
    program_repo: CourseVersionRepoDep,
    member_repo: MemberRepoDep,
    course_repo: CourseRepoDep,
    module_repo: ModuleRepoDep,
    lesson_repo: LessonRepoDep,
) -> EvaluationResponse:
    evaluation = await get_or_raise_not_found(repo.read, evaluation_id, AssignmentEvaluation)
    if evaluation.is_deleted or evaluation.id != evaluation_id:
        raise NotFoundError("Evaluation not found")
    await require_teacher_attempt_course(
        attempt_id=evaluation.attempt_id,
        course_id=uid,
        attempt_repo=attempt_repo,
        assignment_repo=assignment_repo,
        version_repo=version_repo,
        program_repo=program_repo,
        member_repo=member_repo,
        course_repo=course_repo,
        module_repo=module_repo,
        lesson_repo=lesson_repo,
    )
    return EvaluationResponse.model_validate(evaluation)


GetEvaluationDep = Annotated[EvaluationResponse, Depends(read_evaluation)]


async def read_evaluations(
    attempt_id: UUID,
    uid: UUID,
    evaluation_repo: EvaluationRepoDep,
    attempt_repo: AttemptRepoDep,
    assignment_repo: AssignmentRepoDep,
    version_repo: VersionRepoDep,
    program_repo: CourseVersionRepoDep,
    member_repo: MemberRepoDep,
    course_repo: CourseRepoDep,
    module_repo: ModuleRepoDep,
    lesson_repo: LessonRepoDep,
    pagination: Annotated[OffsetPagination, Depends()],
) -> Page[EvaluationResponse]:
    await require_teacher_attempt_course(
        attempt_id=attempt_id,
        course_id=uid,
        attempt_repo=attempt_repo,
        assignment_repo=assignment_repo,
        version_repo=version_repo,
        program_repo=program_repo,
        member_repo=member_repo,
        course_repo=course_repo,
        module_repo=module_repo,
        lesson_repo=lesson_repo,
    )
    reviews = await evaluation_repo.read_attempt_evaluations(attempt_id, pagination)
    return reviews.map(EvaluationResponse.model_validate)


GetEvaluationsDep = Annotated[Page[EvaluationResponse], Depends(read_evaluations)]


async def check_attempt_for_evaluation(
    attempt_id: UUID,
    course_id: UUID,
    attempt_repo: AttemptRepository,
    version_repo: VersionRepository,
    assignment_repo: AssignmentRepository,
    program_repo: CourseVersionRepoDep,
    member_repo: MemberRepoDep,
    course_repo: CourseRepoDep,
    module_repo: ModuleRepoDep,
    lesson_repo: LessonRepoDep,
    evaluation_repo: EvaluationRepoDep,
    score: float | None,
) -> tuple[UUID, UUID]:
    attempt, assignment, member_id = await require_teacher_attempt_course(
        attempt_id=attempt_id,
        course_id=course_id,
        attempt_repo=attempt_repo,
        assignment_repo=assignment_repo,
        version_repo=version_repo,
        program_repo=program_repo,
        member_repo=member_repo,
        course_repo=course_repo,
        module_repo=module_repo,
        lesson_repo=lesson_repo,
    )
    if attempt.status != AttemptStatus.SUBMITTED:
        raise InvalidStateError("Оценить можно только сданную работу")
    settings = await course_repo.read_assignment_settings_for_version(assignment.course_version_id)
    if settings is None or settings.evaluation_policy is AssignmentPolicy.AI_ONLY:
        raise ForbiddenError("Ручная проверка недоступна для этой программы")
    if settings.evaluation_policy is AssignmentPolicy.HYBRID:
        ai_reviews = await evaluation_repo.find_completed(attempt.id, ExaminerType.AI)
        if not ai_reviews:
            raise ForbiddenError("Сначала дождитесь завершения автоматической проверки")

    version = await version_repo.read_with_assignment_id(attempt.assignment_id, attempt.version_id)
    if version is None:
        raise NotFoundError("Версия задания не найдена")
    rules = VersionRules.model_validate(version.rules)
    if score is not None and score > rules.max_score:
        raise BadRequestError(f"Максимальный балл за работу: {rules.max_score}")

    return assignment.id, member_id


async def create_evaluation(
    uid: UUID,
    attempt_id: UUID,
    dto: CreateEvaluationDTO,
    identity: CurrentIdentity,
    attempt_repo: AttemptRepoDep,
    version_repo: VersionRepoDep,
    evaluation_repo: EvaluationRepoDep,
    transaction: EventDispatcherDep,
    assignment_repo: AssignmentRepoDep,
    program_repo: CourseVersionRepoDep,
    member_repo: MemberRepoDep,
    course_repo: CourseRepoDep,
    module_repo: ModuleRepoDep,
    lesson_repo: LessonRepoDep,
) -> EvaluationResponse:
    assignment_id, member_id = await check_attempt_for_evaluation(
        attempt_id=attempt_id,
        attempt_repo=attempt_repo,
        version_repo=version_repo,
        assignment_repo=assignment_repo,
        program_repo=program_repo,
        member_repo=member_repo,
        course_repo=course_repo,
        module_repo=module_repo,
        lesson_repo=lesson_repo,
        evaluation_repo=evaluation_repo,
        course_id=uid,
        score=dto.score,
    )
    existing_evaluation = await evaluation_repo.exist_with_examiner_and_attempt(
        examiner_id=identity.id,
        attempt_id=attempt_id,
    )
    if existing_evaluation:
        raise AlreadyExistsError

    evaluation = AssignmentEvaluation(
        attempt_id=attempt_id,
        examiner_type=ExaminerType.TEACHER,
        examiner_id=identity.id,
        status=EvaluationStatus.COMPLETED,
        result=dto.result,
        score=dto.score,
        feedback=dto.feedback,
        completed_at=current_datetime(),
    )

    await register_lesson_progress_update(
        evaluation=evaluation,
        assignment_id=assignment_id,
        member_id=member_id,
        assignment_repo=assignment_repo,
    )
    await evaluation_repo.create(evaluation)
    await transaction(evaluation)
    return EvaluationResponse.model_validate(evaluation)


CreateEvaluationDep = Annotated[EvaluationResponse, Depends(create_evaluation)]


async def update_evaluation(
    uid: UUID,
    identity: CurrentIdentity,
    evaluation_id: UUID,
    repo: EvaluationRepoDep,
    dto: UpdateEvaluationDTO,
    attempt_repo: AttemptRepoDep,
    version_repo: VersionRepoDep,
    transaction: EventDispatcherDep,
    assignment_repo: AssignmentRepoDep,
    program_repo: CourseVersionRepoDep,
    member_repo: MemberRepoDep,
    course_repo: CourseRepoDep,
    module_repo: ModuleRepoDep,
    lesson_repo: LessonRepoDep,
) -> EvaluationResponse:
    evaluation = await get_or_raise_not_found(repo.read, evaluation_id, AssignmentEvaluation)
    if evaluation.is_deleted or evaluation.id != evaluation_id:
        raise NotFoundError("Evaluation not found")
    if evaluation.examiner_id != identity.id:
        raise ForbiddenError

    assignment_id, member_id = await check_attempt_for_evaluation(
        attempt_id=evaluation.attempt_id,
        attempt_repo=attempt_repo,
        version_repo=version_repo,
        assignment_repo=assignment_repo,
        program_repo=program_repo,
        member_repo=member_repo,
        course_repo=course_repo,
        module_repo=module_repo,
        lesson_repo=lesson_repo,
        evaluation_repo=repo,
        course_id=uid,
        score=dto.score,
    )

    evaluation.edit(
        result=dto.result,
        score=dto.score,
        feedback=dto.feedback,
    )

    if evaluation.result == EvaluationResult.PASSED:
        await register_lesson_progress_update(
            evaluation=evaluation,
            assignment_id=assignment_id,
            member_id=member_id,
            assignment_repo=assignment_repo,
        )

    await repo.update(evaluation)

    await transaction(evaluation)
    return EvaluationResponse.model_validate(evaluation)


UpdateEvaluationDep = Annotated[EvaluationResponse, Depends(update_evaluation)]


async def read_my_attempt_evaluations(
    attempt: GetMyAttemptDep,
    evaluation_repo: EvaluationRepoDep,
    pagination: Annotated[OffsetPagination, Depends()],
) -> Page[EvaluationResponse]:
    evaluations = await evaluation_repo.read_attempt_evaluations(
        attempt_id=attempt.id,
        pagination=pagination,
    )
    return evaluations.map(EvaluationResponse.model_validate)


GetMyAttemptEvaluationsDep = Annotated[
    Page[EvaluationResponse],
    Depends(read_my_attempt_evaluations),
]


async def register_lesson_progress_update(
    evaluation: AssignmentEvaluation,
    *,
    assignment_id: UUID,
    member_id: UUID,
    assignment_repo: AssignmentRepository,
) -> None:
    if not evaluation.is_final_evaluation():
        return
    assignment = await get_or_raise_not_found(
        assignment_repo.read,
        assignment_id,
        Assignment,
    )
    if assignment.unit_type != UnitType.LESSON:
        return

    evaluation.register_event(
        LessonProgressUpdated(
            member_id=member_id,
            lesson_id=assignment.unit_id,
            progress=LessonProgressUpdate(
                **{
                    AssignmentType.PRACTICE: {"practice_completed_at": current_datetime()},
                    AssignmentType.TEST: {"test_completed_at": current_datetime()},
                }[assignment.type]
            ),
        )
    )
