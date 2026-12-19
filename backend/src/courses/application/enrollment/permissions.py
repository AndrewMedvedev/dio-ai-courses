from src.courses.application.catalog.policies import ManageCourseOptions  # noqa: I001
from src.iam.application.dtos.identity import Identity
from src.iam.application.policies import get_permission_policies
from src.iam.domain.permissions.registry import get_permissions
from src.iam.domain.vo import PermissionGrant, PermissionScope

import src.courses.application.assessment.policies
import src.courses.application.catalog.policies
import src.courses.application.enrollment.policies
import src.courses.application.learning.policies  # noqa: F401


def resolve_course_permissions(
    identity: Identity,
    resource: ManageCourseOptions,
) -> set[PermissionGrant]:
    """Вычисляет разрешения пользователя на основании зарегистрированных политик курса."""

    return {
        PermissionGrant(
            permission=permission.code,
            scope=scope,
        )
        for permission in get_permissions()
        if PermissionScope.COURSE in permission.scopes
        for scope, policy in get_permission_policies(permission)
        if scope == PermissionScope.COURSE and policy(identity, resource)
    }
