from ddf.application.dtos import Page
from fastapi import APIRouter, Depends, status

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.assessment.evaluation import (
    CreateEvaluationDep,
    GetEvaluationDep,
    GetEvaluationsDep,
    GetMyAttemptEvaluationsDep,
    UpdateEvaluationDep,
)
from src.courses.api.dependencies.repos import (
    get_course_repo,
)
from src.courses.application.assessment.dtos.evaluation import EvaluationResponse
from src.courses.domain.permissions.assessment import READ_REVIEW, REVIEW
from src.courses.domain.permissions.courses import READ

router = APIRouter(
    prefix="/courses/{uid}/evaluations",
    tags=["Evaluations"],
)


@router.get(
    "/{evaluation_id}",  # noqa: FAST003
    status_code=status.HTTP_200_OK,
    summary="Получить оценку",
    dependencies=[Depends(check_access(READ_REVIEW, get_course_repo))],
)
async def get_evaluation(evaluation: GetEvaluationDep) -> EvaluationResponse:
    return evaluation


@router.get(
    "/attempt/{attempt_id}",  # noqa: FAST003
    status_code=status.HTTP_200_OK,
    summary="Получить ревью попытки",
    dependencies=[Depends(check_access(READ_REVIEW, get_course_repo))],
)
async def get_attempt_evaluations(
    evaluations: GetEvaluationsDep,
) -> Page[EvaluationResponse]:
    return evaluations


@router.post(
    "/{attempt_id}",  # noqa: FAST003
    status_code=status.HTTP_201_CREATED,
    summary="Создать ревью попытки",
    dependencies=[Depends(check_access(REVIEW, get_course_repo))],
)
async def create(evaluation: CreateEvaluationDep) -> EvaluationResponse:
    return evaluation


@router.put(
    "/{evaluation_id}",  # noqa: FAST003
    status_code=status.HTTP_200_OK,
    summary="Изменить своё ревью попытки",
    dependencies=[Depends(check_access(REVIEW, get_course_repo))],
)
async def update(evaluation: UpdateEvaluationDep) -> EvaluationResponse:
    return evaluation


@router.get(
    "/my/attempt/{attempt_id}",  # noqa: FAST003
    status_code=status.HTTP_200_OK,
    summary="Получить все оценки своей попытки",
    dependencies=[Depends(check_access(READ, get_course_repo))],
)
async def get_my_attempt_evaluations(
    evaluations: GetMyAttemptEvaluationsDep,
) -> Page[EvaluationResponse]:
    return evaluations
