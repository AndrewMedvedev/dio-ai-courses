from typing import Annotated

from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page
from fastapi import APIRouter, Body, Depends, Query, status
from pydantic import JsonValue

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.assessment.attempt import (
    GetAttemptDep,
    GetMyAttemptDep,
    GetMyUnitAttemptsDep,
    send_for_check,
    start_attempt,
)
from src.courses.api.dependencies.catalog.lesson import require_lesson_access
from src.courses.api.dependencies.repos import (
    AssignmentRepoDep,
    AttemptRepoDep,
    CourseRepoDep,
    LessonProgressRepoDep,
    MemberRepoDep,
    UnitRepoDep,
    VersionRepoDep,
    get_course_repo,
    get_unit_repo,
)
from src.courses.application.assessment.dtos.attempt import (
    AttemptResponse,
    MyAttemptHistory,
    ReadAttemptBasicInfoDTO,
)
from src.courses.application.assessment.dtos.version import StartAttemptResponse
from src.courses.domain.assessment.enums import AssignmentType, UnitType
from src.courses.domain.permissions.assessment import READ_REVIEW
from src.courses.domain.permissions.courses import READ
from src.iam.dependencies import CurrentIdentity
from src.shared.dependencies import DBSession, EventDispatcherDep

router = APIRouter(
    prefix="/attempts",
    tags=["Attempts"],
)


@router.post(
    "/unit/{uid}/unit-type/{unit_type}/assignment-type/{assignment_type}",
    summary="Начать или продолжить попытку",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(READ, get_unit_repo))],
)
async def start(
    uid: UUID,
    unit_type: UnitType,
    assignment_type: AssignmentType,
    identity: CurrentIdentity,
    member_repo: MemberRepoDep,
    version_repo: VersionRepoDep,
    attempt_repo: AttemptRepoDep,
    unit_repo: UnitRepoDep,
    assignment_repo: AssignmentRepoDep,
    course_repo: CourseRepoDep,
    session: DBSession,
    lesson_progress_repo: LessonProgressRepoDep,
) -> StartAttemptResponse:
    if unit_type == UnitType.LESSON:
        await require_lesson_access(
            uid=uid,
            identity=identity,
            lesson_repo=unit_repo,  # pyright: ignore[reportArgumentType]
            course_repo=course_repo,
            lesson_progress_repo=lesson_progress_repo,
            member_repo=member_repo,
        )
    return await start_attempt(
        assignment_type=assignment_type,
        unit_id=uid,
        user_id=identity.id,
        member_repo=member_repo,
        version_repo=version_repo,
        attempt_repo=attempt_repo,
        unit_repo=unit_repo,
        assignment_repo=assignment_repo,
        course_repo=course_repo,
        session=session,
    )


@router.post(
    "/{attempt_id}/unit/{uid}/submit",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Отправить попытку на проверку",
    dependencies=[Depends(check_access(READ, get_unit_repo))],
)
async def submit(
    uid: UUID,
    attempt_id: UUID,
    answers: Annotated[dict[str, JsonValue], Body(embed=True)],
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
    summary="Получить попытки учеников курса",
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
    summary="Получить ответы ученика",
    dependencies=[Depends(check_access(READ_REVIEW, get_course_repo))],
)
async def get_attempt(attempt: GetAttemptDep) -> AttemptResponse:
    return attempt


@router.get(
    "/{attempt_id}/my/courses/{uid}",  # noqa: FAST003
    summary="Получить мои ответы",
    dependencies=[Depends(check_access(READ, get_course_repo))],
)
async def get_my_attempt(attempt: GetMyAttemptDep) -> AttemptResponse:
    return attempt


@router.get(
    "/my/unit/{uid}/type/{assignment_type}",  # noqa: FAST003
    summary="Получить мои попытки по заданиям раздела",
    dependencies=[Depends(check_access(READ, get_unit_repo))],
)
async def get_my_unit_attempts(attempts: GetMyUnitAttemptsDep) -> Page[MyAttemptHistory]:
    return attempts
