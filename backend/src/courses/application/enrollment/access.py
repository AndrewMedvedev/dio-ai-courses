from uuid import UUID

from ddf.application.exceptions import NotFoundError

from src.courses.application.catalog.policies import ManageCourseOptions
from src.courses.application.catalog.repos.basic import CourseOwnershipRepository
from src.courses.application.enrollment.repos import MemberRepository
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.domain.permissions.courses import READ
from src.iam.application.dtos import Identity
from src.iam.application.policies import authorize
from src.iam.domain.entities import Permission


async def course_access(
    repo: CourseOwnershipRepository,
    member_repo: MemberRepository,
    identity: Identity,
    permission: Permission,
    uid: UUID,
) -> None:
    ownership = await repo.read_course_ownership(uid)

    if ownership is None:
        raise NotFoundError("Course not found")

    course_id, creator_id, version_id = ownership
    organization_id = await repo.read_course_organization_id(uid)
    if organization_id is None:
        raise NotFoundError("Course not found")

    role = await member_repo.read_role(identity.id, course_id)

    if permission == READ and role == MemberRole.MEMBER and version_id is not None:
        member = await member_repo.read_active_member_for_course(identity.id, course_id)
        if member is None or member.course_version_id != version_id:
            raise NotFoundError("Resource not found in member program")

    authorize(
        identity,
        permission,
        ManageCourseOptions(
            creator_id=creator_id,
            organization_id=organization_id,
            member_role=role,
        ),
    )
