# pyright: reportArgumentType=false

from dataclasses import dataclass

from src.courses.application.catalog.policies import ManageCourseOptions
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.domain.permissions.invitations import INVITE
from src.iam.application.dtos.identity import Identity
from src.iam.application.policies import register_policy
from src.iam.domain.vo import PermissionScope


@dataclass(kw_only=True, slots=True)
class InviteCourseOptions(ManageCourseOptions):
    assigned_role: MemberRole


@register_policy(INVITE, PermissionScope.COURSE)
def can_invite_in_course(
    identity: Identity,
    resource: ManageCourseOptions,
) -> bool:
    if identity.organization_id != resource.organization_id:
        return False

    if identity.id == resource.creator_id:
        return True

    if resource.member_role not in {MemberRole.TEACHER, MemberRole.MODERATOR}:
        return False

    if isinstance(resource, InviteCourseOptions):
        return resource.member_role.can_assign(resource.assigned_role)  # pyright: ignore[reportOptionalMemberAccess]

    return True
