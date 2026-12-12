from typing import Annotated

from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page
from ddf.application.exceptions import AlreadyExistsError
from ddf.application.utils import NotFoundError, get_or_raise_not_found
from ddf.domain.exceptions import InvalidStateError
from fastapi import Depends

from src.courses.api.dependencies.assessment.attempt import GetMyAttemptDep
from src.courses.api.dependencies.repos import AttemptRepoDep, EvaluationRepoDep, VersionRepoDep
from src.courses.application.assessment.dtos.evaluation import (
    CreateEvaluationDTO,
    EvaluationResponse,
    UpdateEvaluationDTO,
)
from src.courses.application.assessment.dtos.version import VersionRules
from src.courses.application.assessment.repos.attempt import AttemptRepository
from src.courses.application.assessment.repos.version import VersionRepository
from src.courses.domain.assessment.entities import AssignmentAttempt, AssignmentEvaluation
from src.courses.domain.assessment.enums import AttemptStatus, EvaluationStatus, ExaminerType
from src.iam.dependencies import CurrentIdentity
from src.shared.dependencies import EventDispatcherDep
from src.shared.domain.exceptions import BadRequestError, ForbiddenError
from src.shared.utils.time import current_datetime


async def read_evaluation(evaluation_id: UUID, repo: EvaluationRepoDep) -> EvaluationResponse:
    evaluation = await get_or_raise_not_found(repo.read, evaluation_id, AssignmentEvaluation)
    return EvaluationResponse.model_validate(evaluation)


GetEvaluationDep = Annotated[EvaluationResponse, Depends(read_evaluation)]


async def read_evaluations(
    attempt_id: UUID,
    evaluation_repo: EvaluationRepoDep,
    pagination: Annotated[OffsetPagination, Depends()],
) -> Page[EvaluationResponse]:
    reviews = await evaluation_repo.read_attempt_evaluations(attempt_id, pagination)
    return reviews.map(EvaluationResponse.model_validate)


GetEvaluationsDep = Annotated[Page[EvaluationResponse], Depends(read_evaluations)]


async def check_attempt_for_evaluation(
    attempt_id: UUID,
    attempt_repo: AttemptRepository,
    version_repo: VersionRepository,
    score: float | None,
) -> None:
    attempt = await get_or_raise_not_found(attempt_repo.read, attempt_id, AssignmentAttempt)
    if attempt.status != AttemptStatus.SUBMITTED:
        raise InvalidStateError("Оценить можно только сданную работу")
    version = await version_repo.read_with_assignment_id(attempt.assignment_id, attempt.version_id)
    if version is None:
        raise NotFoundError("Версия задания не найдена")
    rules = VersionRules.model_validate(version.rules)
    if score is not None and score > rules.max_score:
        raise BadRequestError(f"Максимальный балл за работу: {rules.max_score}")


async def create_evaluation(
    attempt_id: UUID,
    dto: CreateEvaluationDTO,
    identity: CurrentIdentity,
    attempt_repo: AttemptRepoDep,
    version_repo: VersionRepoDep,
    evaluation_repo: EvaluationRepoDep,
    transaction: EventDispatcherDep,
) -> EvaluationResponse:
    existing_evaluation = await evaluation_repo.exist_with_examiner_and_attempt(
        examiner_id=identity.id,
        attempt_id=attempt_id,
    )
    if existing_evaluation:
        raise AlreadyExistsError
    await check_attempt_for_evaluation(
        attempt_id=attempt_id,
        attempt_repo=attempt_repo,
        version_repo=version_repo,
        score=dto.score,
    )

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
    await evaluation_repo.create(evaluation)
    await transaction(evaluation)
    return EvaluationResponse.model_validate(evaluation)


CreateEvaluationDep = Annotated[EvaluationResponse, Depends(create_evaluation)]


async def update_evaluation(
    identity: CurrentIdentity,
    evaluation_id: UUID,
    repo: EvaluationRepoDep,
    dto: UpdateEvaluationDTO,
    attempt_repo: AttemptRepoDep,
    version_repo: VersionRepoDep,
    transaction: EventDispatcherDep,
) -> EvaluationResponse:
    evaluation = await get_or_raise_not_found(repo.read, evaluation_id, AssignmentEvaluation)
    if evaluation.examiner_id != identity.id:
        raise ForbiddenError
    await check_attempt_for_evaluation(
        attempt_id=evaluation.attempt_id,
        attempt_repo=attempt_repo,
        version_repo=version_repo,
        score=dto.score,
    )
    evaluation.edit(
        result=dto.result,
        score=dto.score,
        feedback=dto.feedback,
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
