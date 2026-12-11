# pyright: reportArgumentType=false

from src.courses.application.catalog.policies import ManageCourseOptions, can_take_action
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.domain.permissions.assessment import READ_REVIEW, REVIEW
from src.iam.application.dtos.identity import Identity
from src.iam.application.policies import register_policy
from src.iam.domain.vo import PermissionScope


@register_policy(READ_REVIEW, PermissionScope.COURSE)
def can_read_practice(identity: Identity, resource: ManageCourseOptions) -> bool:
    return can_take_action(identity, resource)


@register_policy(REVIEW, PermissionScope.COURSE)
def can_review_practice(identity: Identity, resource: ManageCourseOptions) -> bool:
    if identity.id == resource.creator_id:
        return True

    if resource.member_role is None:
        return False

    return resource.member_role == MemberRole.TEACHER
