from typing import Annotated, Any

from collections.abc import Awaitable, Callable
from uuid import UUID

from fastapi import Depends

from src.courses.api.dependencies.repos import MemberRepoDep
from src.courses.application.catalog.repos import BasicCourseRepository
from src.courses.application.catalog.repos.basic import CourseOwnershipRepository
from src.courses.application.enrollment.access import course_access
from src.iam.dependencies import CurrentIdentity
from src.iam.domain.entities import Permission


def check_access(
    permission: Permission,
    repo_provider: Callable[..., CourseOwnershipRepository],
) -> Callable[..., Awaitable[None]]:
    async def dependency(
        uid: UUID,
        identity: CurrentIdentity,
        member_repo: MemberRepoDep,
        repo: Annotated[
            BasicCourseRepository[Any, Any],
            Depends(repo_provider),
        ],
    ) -> None:
        await course_access(
            repo,
            member_repo,
            identity=identity,
            permission=permission,
            uid=uid,
        )

    return dependency
