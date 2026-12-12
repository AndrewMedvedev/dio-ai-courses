from uuid import UUID

from ddf.application.exceptions import AlreadyExistsError
from ddf.application.utils import get_or_raise_not_found
from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.application.catalog.dtos.course import CourseSettingsDTO
from src.courses.application.catalog.enums import CourseVisibility
from src.courses.application.catalog.repos import CourseRepository
from src.courses.application.enrollment.dtos.member import MemberResponse
from src.courses.application.enrollment.repos import MemberRepository
from src.courses.domain.catalog.entities import Course
from src.courses.domain.catalog.enums import CourseStatus
from src.courses.domain.enrollment.entities import Member
from src.courses.domain.enrollment.vo import MemberRole
from src.iam.application.dtos import Identity
from src.shared.domain.exceptions import ForbiddenError


def map_to_response(member: Member) -> MemberResponse:
    return MemberResponse.model_validate(
        member,
        from_attributes=True,
    )


async def sign_course(
    member_repo: MemberRepository,
    course_repo: CourseRepository,
    session: AsyncSession,
    identity: Identity,
    course_id: UUID,
) -> MemberResponse:

    course = await get_or_raise_not_found(course_repo.read, course_id, Course)
    if course.status != CourseStatus.PUBLISHED:
        raise ForbiddenError
    course_settings = CourseSettingsDTO.model_validate(course.course_settings)
    if course_settings.visibility == CourseVisibility.PRIVATE:
        raise ForbiddenError("Private courses do not allow self-enrollment")
    member = await member_repo.read_with_course_id(identity.id, course_id)
    if member is not None:
        raise AlreadyExistsError(f"Member is already signed for course {course_id}")
    member = Member(course_id=course_id, user_id=identity.id, role=MemberRole.STUDENT)
    await member_repo.create(member)
    await session.commit()
    return map_to_response(member)
