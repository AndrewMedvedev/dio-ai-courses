from uuid import UUID

from src.courses.application.catalog.policies import ManageCourseOptions
from src.courses.application.catalog.repos import BasicCourseRepository
from src.courses.application.enrollment.repos import MemberRepository
from src.iam.application.dtos import Identity
from src.iam.application.policies import authorize
from src.iam.domain.entities import Permission
from src.shared.domain.exceptions import NotFoundError


async def navigation_access(
    repo: BasicCourseRepository,
    member_repo: MemberRepository,
    identity: Identity,
    permission: Permission,
    uid: UUID,
) -> None:
    ownership = await repo.read_course_ownership(uid)

    if ownership is None:
        raise NotFoundError("Course not found")

    course_id, creator_id, _ = ownership

    role = await member_repo.read_role(identity.id, course_id)

    authorize(
        identity,
        permission,
        ManageCourseOptions(creator_id=creator_id, member_role=role),
    )
