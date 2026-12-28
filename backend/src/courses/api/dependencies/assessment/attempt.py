from typing import Annotated

import logging
from dataclasses import dataclass
from secrets import choice
from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page
from ddf.application.events import EventDispatcher
from ddf.application.utils import NotFoundError, get_or_raise_not_found
from ddf.domain.exceptions import InvalidStateError
from fastapi import Depends

from src.courses.ai.external_agents.assignmenter import generate
from src.courses.api.dependencies.repos import (
    AssignmentRepoDep,
    AttemptRepoDep,
    CourseVersionRepoDep,
    LessonProgressRepoDep,
    LessonRepoDep,
    MemberRepoDep,
    UnitRepoDep,
    VersionRepoDep,
)
from src.courses.application.assessment.attempt_rules import (
    build_attempt,
    can_start_attempt,
    read_attempt_rules,
    require_assignment_type_enabled,
    should_generate_assignment,
)
from src.courses.application.assessment.dtos.answer import SubmitAnswers
from src.courses.application.assessment.dtos.attempt import AttemptResponse, MyAttemptHistory
from src.courses.application.assessment.dtos.version import (
    MemberVersionResponse,
    StartAttemptResponse,
)
from src.courses.application.assessment.repos.assignment import AssignmentRepository
from src.courses.application.assessment.repos.attempt import AttemptRepository
from src.courses.application.assessment.repos.version import VersionRepository
from src.courses.application.assessment.services import create_assignment_with_version
from src.courses.application.catalog.dtos.settings import AssignmentSettingsDTO
from src.courses.application.catalog.repos import BasicCourseRepository, CourseVersionRepository
from src.courses.application.enrollment.repos import MemberRepository
from src.courses.application.learning.access import require_lesson_navigation
from src.courses.domain.assessment.entities import AssignmentAttempt, AssignmentVersion
from src.courses.domain.assessment.enums import (
    AssignmentSource,
    AssignmentType,
    AttemptStatus,
    UnitType,
)
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.domain.enrollment.entities import Member
from src.courses.domain.enrollment.vo import MemberRole
from src.iam.dependencies import CurrentIdentity
from src.shared.dependencies import DBSession
from src.shared.domain.exceptions import ForbiddenError
from src.shared.utils.time import current_datetime

logger = logging.getLogger(__name__)


async def require_course_member_for_unit(
    unit_id: UUID,
    user_id: UUID,
    unit_repo: BasicCourseRepository,
    member_repo: MemberRepository,
) -> tuple[Member, UUID, UUID]:
    ownership = await unit_repo.read_course_ownership(unit_id)
    if ownership is None:
        raise NotFoundError("Assignment unit not found")

    course_id, _, course_version_id = ownership

    member = await member_repo.read_active_member_for_course(
        user_id=user_id,
        course_id=course_id,
    )

    if (
        member is None
        or course_version_id is None
        or member.course_version_id != course_version_id
    ):
        raise ForbiddenError

    return member, course_id, course_version_id


@dataclass(frozen=True, slots=True)
class AttemptContext:
    unit_id: UUID
    unit_type: UnitType
    member_id: UUID
    course_id: UUID
    course_version: UUID
    user_id: UUID


async def require_attempt_context(
    uid: UUID,
    unit_type: UnitType,
    identity: CurrentIdentity,
    unit_repo: UnitRepoDep,
    member_repo: MemberRepoDep,
    lesson_repo: LessonRepoDep,
    program_repo: CourseVersionRepoDep,
    lesson_progress_repo: LessonProgressRepoDep,
) -> AttemptContext:
    member, course_id, course_version = await require_course_member_for_unit(
        unit_id=uid,
        user_id=identity.id,
        unit_repo=unit_repo,
        member_repo=member_repo,
    )

    if unit_type == UnitType.LESSON:
        await require_lesson_navigation(
            lesson_id=uid,
            member=member,
            lesson_repo=lesson_repo,
            course_version_repo=program_repo,
            progress_repo=lesson_progress_repo,
        )

    return AttemptContext(
        unit_id=uid,
        unit_type=unit_type,
        member_id=member.id,
        course_id=course_id,
        course_version=course_version,
        user_id=identity.id,
    )


RequireAttemptContextDep = Annotated[
    AttemptContext,
    Depends(require_attempt_context),
]


async def try_resume_attempt(
    attempt: AssignmentAttempt,
    version_repo: VersionRepository,
) -> StartAttemptResponse | None:
    version = await version_repo.read_with_assignment_id(
        attempt.assignment_id,
        attempt.version_id,
    )
    if version is None:
        raise NotFoundError("Assignment version for the attempt not found")

    rules = read_attempt_rules(version)

    if attempt.deadline_reached(
        at=current_datetime(),
        due_at=rules.due_at,
    ):
        return None

    return StartAttemptResponse(
        attempt_id=attempt.id,
        version=MemberVersionResponse.model_validate(version),
    )


async def select_assignment_version(
    context: AttemptContext,
    assignment_type: AssignmentType,
    assignment_repo: AssignmentRepository,
    attempt_repo: AttemptRepository,
    version_repo: VersionRepository,
    program_repo: CourseVersionRepository,
    unit_repo: BasicCourseRepository,
) -> AssignmentVersion:
    program = await program_repo.read(context.course_version)
    if program is None:
        raise NotFoundError("Member course program not found")
    settings = AssignmentSettingsDTO.model_validate(program.assignment_settings)

    require_assignment_type_enabled(settings, assignment_type)

    pool = await assignment_repo.list_ids_for_unit(
        unit_id=context.unit_id,
        unit_type=context.unit_type,
        assignment_type=assignment_type,
    )

    if program.status == CourseVersionStatus.PUBLISHED and should_generate_assignment(
        settings, len(pool)
    ):
        pool = await assignment_repo.list_ids_for_unit(
            unit_id=context.unit_id,
            unit_type=context.unit_type,
            assignment_type=assignment_type,
        )
        if len(pool) < settings.pool_size:
            generated_assignment = await generate(unit_repo, context.unit_id, assignment_type)
            _, version = await create_assignment_with_version(
                unit_id=context.unit_id,
                unit_type=context.unit_type,
                dto=generated_assignment,
                source=AssignmentSource.AI,
                assignment_repo=assignment_repo,
                version_repo=version_repo,
            )
            return version

    if not pool:
        raise NotFoundError("No published assignments for this unit and course version")

    now = current_datetime()
    candidates = list(pool)
    while candidates:
        assignment_id = choice(candidates)
        candidates.remove(assignment_id)
        version = await version_repo.read_latest_version(assignment_id)
        if version is None:
            continue
        rules = read_attempt_rules(version)
        number = await get_next_attempt_number(
            version=version,
            member_id=context.member_id,
            attempt_repo=attempt_repo,
        )
        if can_start_attempt(rules, now=now, number=number):
            return version

    raise InvalidStateError("No assignment is currently available for a new attempt")


async def get_next_attempt_number(
    version: AssignmentVersion,
    member_id: UUID,
    attempt_repo: AttemptRepository,
) -> int:
    last = await attempt_repo.read_last_for_version(
        assignment_id=version.assignment_id,
        version_id=version.id,
        member_id=member_id,
    )
    return last.attempt + 1 if last is not None else 1


async def start_attempt(
    context: RequireAttemptContextDep,
    assignment_type: AssignmentType,
    attempt_repo: AttemptRepoDep,
    assignment_repo: AssignmentRepoDep,
    version_repo: VersionRepoDep,
    program_repo: CourseVersionRepoDep,
    session: DBSession,
    unit_repo: UnitRepoDep,
) -> StartAttemptResponse:
    active_attempt = await attempt_repo.read_in_progress_attempt(
        unit_id=context.unit_id,
        member_id=context.member_id,
        unit_type=context.unit_type,
        assignment_type=assignment_type,
        course_version_id=context.course_version,
    )

    if active_attempt is not None:
        response = await try_resume_attempt(active_attempt, version_repo)
        if response is not None:
            return response

    version = await select_assignment_version(
        context=context,
        assignment_type=assignment_type,
        assignment_repo=assignment_repo,
        attempt_repo=attempt_repo,
        version_repo=version_repo,
        program_repo=program_repo,
        unit_repo=unit_repo,
    )

    number = await get_next_attempt_number(
        version=version,
        member_id=context.member_id,
        attempt_repo=attempt_repo,
    )

    attempt = build_attempt(
        version=version,
        member_id=context.member_id,
        number=number,
        now=current_datetime(),
    )
    response = StartAttemptResponse(
        attempt_id=attempt.id,
        version=MemberVersionResponse.model_validate(version),
    )

    if active_attempt is not None:
        active_attempt.expire()
        if await attempt_repo.finish_attempt(active_attempt) is None:
            raise InvalidStateError("Attempt is no longer in progress")

    await attempt_repo.create(attempt)
    await session.commit()

    return response


StartAttemptDep = Annotated[
    StartAttemptResponse,
    Depends(start_attempt),
]


async def send_for_check(
    unit_id: UUID,
    unit_type: UnitType,
    user_id: UUID,
    member_repo: MemberRepository,
    unit_repo: BasicCourseRepository,
    answers: SubmitAnswers,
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
    attempt = await attempt_repo.read(attempt_id)
    if attempt is None or attempt.is_deleted:
        raise NotFoundError("Assignment attempt not found")
    if attempt.member_id != member.id:
        raise ForbiddenError
    if attempt.status != AttemptStatus.IN_PROGRESS:
        raise InvalidStateError("Attempt is not open for submission")
    assignment = await assignment_repo.read(attempt.assignment_id)
    if assignment is None or assignment.is_deleted:
        raise NotFoundError("Assignment for the attempt not found")
    if assignment.unit_id != unit_id or assignment.unit_type is not unit_type:
        raise NotFoundError("Assignment does not belong to the unit specified in the URL.")
    ownership = await assignment_repo.read_course_ownership(assignment.id)

    if (
        ownership is None
        or ownership[0] != member.course_id
        or ownership[2] != member.course_version_id
    ):
        raise ForbiddenError

    if attempt.assignment_id != assignment.id:
        raise NotFoundError("Attempt does not belong to the assignment")

    assignment_version = await version_repo.read_with_assignment_id(
        attempt.assignment_id,
        attempt.version_id,
    )
    if assignment_version is None:
        raise NotFoundError("Assignment version for the attempt not found")

    rules = read_attempt_rules(assignment_version)
    attempt.submit(
        answers=answers.model_dump(mode="json"),
        at=current_datetime(),
        due_at=rules.due_at,
    )
    if await attempt_repo.finish_attempt(attempt) is None:
        raise InvalidStateError("Attempt is not open for submission")
    await transaction(attempt)
    logger.info(
        "Submitted attempt event published: attempt_id=%s assignment_id=%s member_id=%s",
        attempt.id,
        attempt.assignment_id,
        attempt.member_id,
    )

    if attempt.status == AttemptStatus.EXPIRED:
        raise InvalidStateError()


async def read_attempt(
    attempt_id: UUID,
    uid: UUID,
    repo: AttemptRepoDep,
    assignment_repo: AssignmentRepoDep,
    program_repo: CourseVersionRepoDep,
    version_repo: VersionRepoDep,
    member_repo: MemberRepoDep,
) -> AttemptResponse:
    attempt = await get_or_raise_not_found(repo.read, attempt_id, AssignmentAttempt)
    if attempt.is_deleted or attempt.id != attempt_id:
        raise NotFoundError("Attempt not found")
    assignment = await assignment_repo.read(attempt.assignment_id)
    if assignment is None or assignment.is_deleted or assignment.id != attempt.assignment_id:
        raise NotFoundError("Attempt not found")
    revision = await version_repo.read_with_assignment_id(assignment.id, attempt.version_id)
    if revision is None:
        raise NotFoundError("Assignment version not found")
    ownership = await assignment_repo.read_course_ownership(assignment.id)
    if ownership is None or ownership[0] != uid:
        raise NotFoundError("Attempt not found in the specified course")

    course_id, _, course_version_id = ownership

    program = await program_repo.read_with_course_id(
        course_id,
        course_version_id,
    )

    member = await member_repo.read(attempt.member_id)

    if (
        program is None
        or program.is_deleted
        or program.status not in {CourseVersionStatus.PUBLISHED, CourseVersionStatus.ARCHIVED}
        or program.course_id != uid
        or member is None
        or member.is_deleted
        or member.id != attempt.member_id
        or member.role is not MemberRole.MEMBER
        or member.course_id != uid
        or member.course_version_id != program.id
    ):
        raise NotFoundError("Attempt not found in the specified course")
    return AttemptResponse.model_validate(attempt)


GetAttemptDep = Annotated[AttemptResponse, Depends(read_attempt)]


async def read_my_attempt(
    uid: UUID,
    attempt: GetAttemptDep,
    identity: CurrentIdentity,
    member_repo: MemberRepoDep,
) -> AttemptResponse:
    member = await member_repo.read_active_member_for_course(user_id=identity.id, course_id=uid)
    if member is None or member.id != attempt.member_id:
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
