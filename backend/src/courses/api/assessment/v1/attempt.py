from typing import Annotated

from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page
from fastapi import APIRouter, Depends, Query, status

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.assessment.attempt import (
    GetAttemptDep,
    GetMyAttemptDep,
    GetMyUnitAttemptsDep,
    StartAttemptDep,
    send_for_check,
)
from src.courses.api.dependencies.repos import (
    AssignmentRepoDep,
    AttemptRepoDep,
    MemberRepoDep,
    UnitRepoDep,
    VersionRepoDep,
    get_course_repo,
    get_unit_repo,
)
from src.courses.application.assessment.dtos.answer import SubmitAnswers
from src.courses.application.assessment.dtos.attempt import (
    AttemptResponse,
    MyAttemptHistory,
    ReadAttemptBasicInfoDTO,
)
from src.courses.application.assessment.dtos.version import StartAttemptResponse
from src.courses.domain.assessment.enums import UnitType
from src.courses.domain.permissions.assessment import READ_REVIEW
from src.courses.domain.permissions.courses import READ
from src.iam.dependencies import CurrentIdentity
from src.shared.dependencies import EventDispatcherDep

router = APIRouter(
    prefix="/attempts",
    tags=["Attempts"],
)


@router.post(
    "/unit/{uid}/unit-type/{unit_type}/assignment-type/{assignment_type}",  # noqa: FAST003
    summary="Начать или продолжить попытку",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(READ, get_unit_repo))],
)
async def start(
    attempt: StartAttemptDep,
) -> StartAttemptResponse:
    return attempt


@router.post(
    "/{attempt_id}/unit/{uid}/unit-type/{unit_type}/submit",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Отправить попытку на проверку",
    dependencies=[Depends(check_access(READ, get_unit_repo))],
)
async def submit(
    uid: UUID,
    unit_type: UnitType,
    attempt_id: UUID,
    answers: SubmitAnswers,
    identity: CurrentIdentity,
    member_repo: MemberRepoDep,
    version_repo: VersionRepoDep,
    attempt_repo: AttemptRepoDep,
    assignment_repo: AssignmentRepoDep,
    unit_repo: UnitRepoDep,
    transaction: EventDispatcherDep,
) -> None:
    await send_for_check(
        unit_id=uid,
        unit_type=unit_type,
        user_id=identity.id,
        member_repo=member_repo,
        unit_repo=unit_repo,
        answers=answers,
        attempt_id=attempt_id,
        attempt_repo=attempt_repo,
        version_repo=version_repo,
        assignment_repo=assignment_repo,
        transaction=transaction,
    )


@router.get(
    "/courses/{uid}",
    summary="Получить попытки участников курса",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(READ_REVIEW, get_course_repo))],
)
async def get_course_attempts(
    uid: UUID,
    attempt_repo: AttemptRepoDep,
    pagination: Annotated[OffsetPagination, Depends()],
    needs_review: Annotated[
        bool | None,
        Query(description="Требуется ли действие преподавателя сейчас"),
    ] = None,
) -> Page[ReadAttemptBasicInfoDTO]:
    return await attempt_repo.read_course_attempts(
        course_id=uid,
        pagination=pagination,
        needs_review=needs_review,
    )


@router.get(
    "/{attempt_id}/courses/{uid}",  # noqa: FAST003
    status_code=status.HTTP_200_OK,
    summary="Получить ответы участника",
    dependencies=[Depends(check_access(READ_REVIEW, get_course_repo))],
)
async def get_attempt(attempt: GetAttemptDep) -> AttemptResponse:
    return attempt


@router.get(
    "/{attempt_id}/my/courses/{uid}",  # noqa: FAST003
    status_code=status.HTTP_200_OK,
    summary="Получить мои ответы",
    dependencies=[Depends(check_access(READ, get_course_repo))],
)
async def get_my_attempt(attempt: GetMyAttemptDep) -> AttemptResponse:
    return attempt


@router.get(
    "/my/unit/{uid}/unit-type/{unit_type}/type/{assignment_type}",  # noqa: FAST003
    status_code=status.HTTP_200_OK,
    summary="Получить мои попытки по заданиям раздела",
    dependencies=[Depends(check_access(READ, get_unit_repo))],
)
async def get_my_unit_attempts(attempts: GetMyUnitAttemptsDep) -> Page[MyAttemptHistory]:
    return attempts
