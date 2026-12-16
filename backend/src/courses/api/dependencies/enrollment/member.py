from typing import Annotated

from uuid import UUID

from ddf.application.exceptions import AlreadyExistsError, NotFoundError
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.api.dependencies.repos import CourseRepoDep, MemberRepoDep
from src.courses.application.catalog.policies import ManageCourseOptions
from src.courses.application.catalog.repos import CourseRepository, CourseVersionRepository
from src.courses.application.enrollment.dtos.member import MemberResponse
from src.courses.application.enrollment.permissions import resolve_course_permissions
from src.courses.application.enrollment.repos import MemberRepository
from src.courses.domain.catalog.enums import (
    CourseEnrollmentMode,
    CourseVersionStatus,
    CourseVisibility,
)
from src.courses.domain.enrollment.entities import Member
from src.courses.domain.enrollment.vo import MemberRole
from src.iam.application.dtos import Identity
from src.iam.dependencies import CurrentIdentity
from src.iam.domain.exceptions import PermissionDeniedError
from src.iam.domain.vo import PermissionGrant
from src.shared.domain.exceptions import ForbiddenError


def map_to_response(member: Member) -> MemberResponse:
    return MemberResponse.model_validate(
        member,
        from_attributes=True,
    )


async def sign_course(
    member_repo: MemberRepository,
    course_repo: CourseRepository,
    version_repo: CourseVersionRepository,
    session: AsyncSession,
    identity: Identity,
    course_id: UUID,
) -> MemberResponse:

    try:
        course = await course_repo.lock_for_update(course_id)
        if course is None:
            raise ForbiddenError
        if identity.organization_id != course.organization_id:
            raise ForbiddenError
        if course.archived_at is not None:
            raise ForbiddenError("Archived courses do not allow new enrollments")
        if course.visibility == CourseVisibility.PRIVATE:
            raise ForbiddenError("Private courses do not allow self-enrollment")
        if course.enrollment_mode != CourseEnrollmentMode.OPEN:
            raise ForbiddenError("This course requires an invitation")
        if course.published_version_id is None:
            raise ForbiddenError("The course has no published program")
        version = await version_repo.read_for_course(course_id, course.published_version_id)
        if version is None or version.status is not CourseVersionStatus.PUBLISHED:
            raise ForbiddenError("The published program is unavailable")
        member = await member_repo.read_with_course_id(identity.id, course_id)
        if member is not None or await member_repo.exists(identity.id, course_id):
            raise AlreadyExistsError(f"Member is already signed for course {course_id}")
        member = Member(
            course_id=course_id,
            course_version_id=version.id,
            user_id=identity.id,
            role=MemberRole.STUDENT,
        )
        await member_repo.create(member)
        await session.commit()
        return map_to_response(member)
    except BaseException:
        await session.rollback()
        raise


async def get_course_permissions(
    uid: UUID,
    identity: CurrentIdentity,
    course_repo: CourseRepoDep,
    member_repo: MemberRepoDep,
) -> set[PermissionGrant]:

    ownership = await course_repo.read_course_ownership(uid)

    if ownership is None:
        raise NotFoundError("Course not found")

    resolved_course_id, creator_id, _ = ownership
    organization_id = await course_repo.read_course_organization_id(resolved_course_id)
    if organization_id is None:
        raise NotFoundError("Course not found")

    member_role = await member_repo.read_role(
        identity.id,
        resolved_course_id,
    )

    if identity.id != creator_id and member_role is None:
        raise PermissionDeniedError("Access denied to course.")

    return resolve_course_permissions(
        identity=identity,
        resource=ManageCourseOptions(
            creator_id=creator_id,
            organization_id=organization_id,
            member_role=member_role,
        ),
    )


GetMemberPermsDep = Annotated[set[PermissionGrant], Depends(get_course_permissions)]
