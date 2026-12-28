from typing import Annotated

from uuid import UUID

from ddf.application.exceptions import AlreadyExistsError, NotFoundError
from ddf.application.utils import get_or_raise_not_found
from fastapi import Depends

from src.courses.api.dependencies.repos import CourseRepoDep, CourseVersionRepoDep, MemberRepoDep
from src.courses.application.catalog.policies import ManageCourseOptions
from src.courses.application.enrollment.dtos.member import MemberResponse
from src.courses.application.enrollment.permissions import resolve_course_permissions
from src.courses.domain.catalog.entities import Course
from src.courses.domain.catalog.enums import (
    CourseEnrollmentMode,
    CourseVersionStatus,
    CourseVisibility,
)
from src.courses.domain.enrollment.entities import Member
from src.courses.domain.enrollment.vo import MemberRole
from src.iam.dependencies import CurrentIdentity
from src.iam.domain.exceptions import PermissionDeniedError
from src.iam.domain.vo import PermissionGrant
from src.shared.dependencies import DBSession
from src.shared.domain.exceptions import ForbiddenError


async def sign_course(
    member_repo: MemberRepoDep,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    session: DBSession,
    identity: CurrentIdentity,
    course_id: UUID,
) -> MemberResponse:

    course = await get_or_raise_not_found(course_repo.read, course_id, Course)
    if course.visibility == CourseVisibility.PRIVATE:
        raise ForbiddenError("Private courses do not allow self-enrollment")
    if course.enrollment_mode != CourseEnrollmentMode.OPEN:
        raise ForbiddenError("This course requires an invitation")
    if course.published_version_id is None:
        raise ForbiddenError("The course has no published program")

    version = await version_repo.read_with_course_id(course_id, course.published_version_id)
    if version is None or version.status is not CourseVersionStatus.PUBLISHED:
        raise ForbiddenError("The published program is unavailable")

    if await member_repo.exists(identity.id, course_id):
        raise AlreadyExistsError(f"Member is already signed for course {course_id}")

    member = Member(
        course_id=course_id,
        course_version_id=course.published_version_id,
        user_id=identity.id,
        role=MemberRole.MEMBER,
    )
    await member_repo.create(member)
    await session.commit()
    return MemberResponse.model_validate(
        member,
        from_attributes=True,
    )


SignCourseDep = Annotated[MemberResponse, Depends(sign_course)]


async def get_course_permissions(
    uid: UUID,
    identity: CurrentIdentity,
    version_repo: CourseVersionRepoDep,
    member_repo: MemberRepoDep,
) -> set[PermissionGrant]:

    ownership = await version_repo.read_course_ownership(uid)

    if ownership is None:
        raise NotFoundError("Course not found")

    course_id, creator_id, course_version_id = ownership
    organization_id = await version_repo.read_course_organization_id(course_version_id)
    if organization_id is None:
        raise NotFoundError("Course not found")

    member_role = await member_repo.read_role(
        identity.id,
        course_id,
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
