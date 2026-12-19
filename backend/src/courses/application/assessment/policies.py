# pyright: reportArgumentType=false

from src.courses.application.catalog.policies import ManageCourseOptions
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.domain.permissions.assessment import READ_REVIEW, REVIEW
from src.iam.application.dtos.identity import Identity
from src.iam.application.policies import register_policy
from src.iam.domain.vo import PermissionScope


@register_policy(READ_REVIEW, PermissionScope.COURSE)
def can_read_practice(identity: Identity, resource: ManageCourseOptions) -> bool:
    return (
        READ_REVIEW.code in identity.permissions
        and identity.organization_id == resource.organization_id
        and (
            identity.id == resource.creator_id
            or resource.member_role in {MemberRole.TEACHER, MemberRole.MODERATOR}
        )
    )


@register_policy(REVIEW, PermissionScope.COURSE)
def can_review_practice(identity: Identity, resource: ManageCourseOptions) -> bool:
    return (
        REVIEW.code in identity.permissions
        and identity.organization_id == resource.organization_id
        and (identity.id == resource.creator_id or resource.member_role == MemberRole.TEACHER)
    )
