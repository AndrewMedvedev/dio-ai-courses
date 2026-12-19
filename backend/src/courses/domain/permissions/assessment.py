from src.iam.domain.entities import Permission
from src.iam.domain.permissions.registry import register_permission
from src.iam.domain.vo import PermissionScope

READ_REVIEW = register_permission(
    Permission(
        resource="assessment",
        action="read_review",
        scopes=frozenset(
            {
                PermissionScope.OWN,
                PermissionScope.ORGANIZATION,
                PermissionScope.COURSE,
            }
        ),
        title="Просмотр практик участников",
    ),
)

REVIEW = register_permission(
    Permission(
        resource="assessment",
        action="review",
        scopes=frozenset(
            {
                PermissionScope.OWN,
                PermissionScope.ORGANIZATION,
                PermissionScope.COURSE,
            }
        ),
        title="Проверка практик участников",
    ),
)
