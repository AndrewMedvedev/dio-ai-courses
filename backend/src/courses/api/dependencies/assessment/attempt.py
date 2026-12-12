from typing import Annotated, Any

from secrets import choice
from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page
from ddf.application.events import EventDispatcher
from ddf.application.utils import NotFoundError, get_or_raise_not_found
from ddf.domain.exceptions import InvalidStateError
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.api.dependencies.repos import AttemptRepoDep, MemberRepoDep, UnitRepoDep
from src.courses.application.assessment.attempt_rules import (
    calculate_expires_at,
    can_start_attempt,
    read_attempt_rules,
    require_assignment_type_enabled,
)
from src.courses.application.assessment.dtos.attempt import AttemptResponse, MyAttemptHistory
from src.courses.application.assessment.dtos.version import (
    MemberVersionResponse,
    StartAttemptResponse,
)
from src.courses.application.assessment.repos.assignment import AssignmentRepository
from src.courses.application.assessment.repos.attempt import AttemptRepository
from src.courses.application.assessment.repos.version import VersionRepository
from src.courses.application.catalog.repos import BasicCourseRepository
from src.courses.application.catalog.repos.course import CourseRepository
from src.courses.application.enrollment.repos import MemberRepository
from src.courses.domain.assessment.entities import AssignmentAttempt
from src.courses.domain.assessment.enums import (
    AssignmentType,
    AttemptStatus,
    UnitType,
)
from src.courses.domain.enrollment.entities import Member
from src.iam.dependencies import CurrentIdentity
from src.shared.domain.exceptions import ForbiddenError
from src.shared.utils.time import current_datetime


async def require_course_member_for_unit(
    unit_id: UUID,
    user_id: UUID,
    unit_repo: BasicCourseRepository,
    member_repo: MemberRepository,
) -> tuple[Member, UUID, int]:
    ownership = await unit_repo.read_course_ownership(unit_id)
    if ownership is None:
        raise NotFoundError
    course_id, _, version = ownership
    member = await member_repo.read_with_course_id(user_id=user_id, course_id=course_id)
    if member is None:
        raise ForbiddenError
    return member, course_id, version


async def start_attempt(
    assignment_type: AssignmentType,
    unit_id: UUID,
    user_id: UUID,
    member_repo: MemberRepository,
    version_repo: VersionRepository,
    attempt_repo: AttemptRepository,
    unit_repo: BasicCourseRepository,
    assignment_repo: AssignmentRepository,
    course_repo: CourseRepository,
    session: AsyncSession,
) -> StartAttemptResponse:
    member, course_id, course_version = await require_course_member_for_unit(
        unit_id=unit_id,
        user_id=user_id,
        member_repo=member_repo,
        unit_repo=unit_repo,
    )

    in_progress_attempt = await attempt_repo.read_in_progress_attempt(
        unit_id=unit_id,
        member_id=member.id,
        assignment_type=assignment_type,
        course_version=course_version,
    )
    if in_progress_attempt is not None:
        active_version = await version_repo.read(in_progress_attempt.version_id)
        if active_version is None:
            raise NotFoundError("Assignment version for the attempt not found")

        rules = read_attempt_rules(active_version)
        if not in_progress_attempt.deadline_reached(
            at=current_datetime(),
            due_at=rules.due_at,
        ):
            return StartAttemptResponse(
                attempt_id=in_progress_attempt.id,
                version=MemberVersionResponse.model_validate(active_version),
            )

    settings = await course_repo.read_assignment_settings(course_id)
    if settings is None:
        raise NotFoundError("Course assignment settings not found")
    require_assignment_type_enabled(settings, assignment_type)

    pool = await assignment_repo.list_ids_for_unit(
        unit_id,
        course_version=course_version,
        assignment_type=assignment_type,
    )
    if not pool:
        raise NotFoundError("No published assignments for this unit and course version")
    assignment_version = await version_repo.read_at_course_version(
        choice(pool),
        course_version=course_version,
    )
    if assignment_version is None:
        raise NotFoundError("Assignment version for the course version not found")
    rules = read_attempt_rules(assignment_version)
    last = await attempt_repo.read_last_for_version(
        assignment_id=assignment_version.assignment_id,
        version_id=assignment_version.id,
        member_id=member.id,
    )

    number = last.attempt + 1 if last is not None else 1
    now = current_datetime()
    if not can_start_attempt(rules, now=now, number=number):
        raise InvalidStateError("No assignment is currently available for a new attempt")
    attempt = AssignmentAttempt(
        assignment_id=assignment_version.assignment_id,
        version_id=assignment_version.id,
        member_id=member.id,
        attempt=number,
        status=AttemptStatus.IN_PROGRESS,
        expires_at=calculate_expires_at(rules, now=now),
    )
    response = StartAttemptResponse(
        attempt_id=attempt.id,
        version=MemberVersionResponse.model_validate(assignment_version),
    )

    if in_progress_attempt is not None:
        in_progress_attempt.expire()
        await attempt_repo.update(in_progress_attempt)

    await attempt_repo.create(attempt)
    await session.commit()
    return response


async def send_for_check(
    unit_id: UUID,
    user_id: UUID,
    member_repo: MemberRepository,
    unit_repo: BasicCourseRepository,
    answers: dict[str, Any],
    attempt_id: UUID,
    attempt_repo: AttemptRepository,
    version_repo: VersionRepository,
    transaction: EventDispatcher,
    assignment_repo: AssignmentRepository,
) -> None:
    member, _, _ = await require_course_member_for_unit(
        unit_id=unit_id,
        user_id=user_id,
        member_repo=member_repo,
        unit_repo=unit_repo,
    )
    attempt = await attempt_repo.read_for_lock(attempt_id)
    if attempt is None or attempt.is_deleted:
        raise NotFoundError("Assignment attempt not found")
    if attempt.member_id != member.id:
        raise ForbiddenError
    if attempt.status != AttemptStatus.IN_PROGRESS:
        raise InvalidStateError("Attempt is not open for submission")
    assignment = await assignment_repo.read(attempt.assignment_id)
    if assignment is None or assignment.is_deleted:
        raise NotFoundError("Assignment for the attempt not found")
    if assignment.unit_id != unit_id:
        raise ValueError("Assignment does not belong to the unit specified in the URL.")

    assignment_version = await version_repo.read_with_assignment_id(
        attempt.assignment_id,
        attempt.version_id,
    )
    if assignment_version is None:
        raise NotFoundError("Assignment version for the attempt not found")

    rules = read_attempt_rules(assignment_version)
    now = current_datetime()
    attempt.submit(answers=answers, at=now, due_at=rules.due_at)
    await attempt_repo.update(attempt)
    await transaction(attempt)
    if attempt.status == AttemptStatus.EXPIRED:
        raise InvalidStateError()


async def read_attempt(
    attempt_id: UUID,
    repo: AttemptRepoDep,
) -> AttemptResponse:
    attempt = await get_or_raise_not_found(repo.read, attempt_id, AssignmentAttempt)
    return AttemptResponse.model_validate(attempt)


GetAttemptDep = Annotated[AttemptResponse, Depends(read_attempt)]


async def read_my_attempt(
    uid: UUID,
    attempt: GetAttemptDep,
    identity: CurrentIdentity,
    member_repo: MemberRepoDep,
) -> AttemptResponse:
    member = await member_repo.read_with_course_id(user_id=identity.id, course_id=uid)
    if member is None:
        raise ForbiddenError
    if member.id != attempt.member_id:
        raise ForbiddenError
    return attempt


GetMyAttemptDep = Annotated[AttemptResponse, Depends(read_my_attempt)]


async def read_my_unit_attempts(
    uid: UUID,
    unit_type: UnitType,
    assignment_type: AssignmentType,
    identity: CurrentIdentity,
    unit_repo: UnitRepoDep,
    member_repo: MemberRepoDep,
    attempt_repo: AttemptRepoDep,
    pagination: Annotated[OffsetPagination, Depends()],
) -> Page[MyAttemptHistory]:
    member, course_id, _ = await require_course_member_for_unit(
        unit_id=uid,
        user_id=identity.id,
        unit_repo=unit_repo,
        member_repo=member_repo,
    )

    return await attempt_repo.read_member_unit_attempts(
        course_id=course_id,
        member_id=member.id,
        unit_id=uid,
        unit_type=unit_type,
        assignment_type=assignment_type,
        pagination=pagination,
    )


GetMyUnitAttemptsDep = Annotated[Page[MyAttemptHistory], Depends(read_my_unit_attempts)]
