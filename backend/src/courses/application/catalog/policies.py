# pyright: reportArgumentType=false

from dataclasses import dataclass
from uuid import UUID

from src.courses.application.catalog.dtos.settings import AssignmentSettingsDTO, CourseSettingsDTO
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.domain.permissions.courses import DELETE, UPDATE
from src.courses.domain.permissions.courses import READ as READ_COURSE
from src.iam.application.dtos.identity import Identity
from src.iam.application.policies import register_policy
from src.iam.domain.vo import PermissionScope


@dataclass(kw_only=True, slots=True)
class ManageCourseOptions:
    creator_id: UUID
    organization_id: UUID
    member_role: MemberRole | None


@dataclass(kw_only=True, slots=True)
class ManageNavigationOptions:
    course_settings: CourseSettingsDTO
    assignment_settings: AssignmentSettingsDTO
    member_role: MemberRole | None


@register_policy(DELETE, PermissionScope.COURSE)
def can_delete_course(identity: Identity, resource: ManageCourseOptions) -> bool:
    return (
        DELETE.code in identity.permissions
        and identity.organization_id == resource.organization_id
        and identity.id == resource.creator_id
    )


@register_policy(UPDATE, PermissionScope.COURSE)
def can_update_course(identity: Identity, resource: ManageCourseOptions) -> bool:
    if (
        UPDATE.code not in identity.permissions
        or identity.organization_id != resource.organization_id
    ):
        return False
    if identity.id == resource.creator_id:
        return True

    if resource.member_role is None:
        return False

    return resource.member_role == MemberRole.TEACHER


@register_policy(READ_COURSE, PermissionScope.COURSE)
def can_read_course(identity: Identity, resource: ManageCourseOptions) -> bool:
    if (
        READ_COURSE.code not in identity.permissions
        or identity.organization_id != resource.organization_id
    ):
        return False
    if identity.id == resource.creator_id:
        return True
    return resource.member_role is not None


def can_take_action(identity: Identity, resource: ManageCourseOptions) -> bool:
    if identity.id == resource.creator_id:
        return True

    if resource.member_role is None:
        return False

    return resource.member_role in {MemberRole.TEACHER, MemberRole.MODERATOR}
