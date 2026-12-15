from typing import Annotated

from uuid import UUID

from ddf.application.exceptions import AlreadyExistsError, NotFoundError
from fastapi import Depends

from src.courses.api.dependencies.learning.course_progress import GetMemberDep
from src.courses.api.dependencies.repos import (
    CourseProgressRepoDep,
    MemberRepoDep,
    ModuleProgressRepoDep,
    ModuleRepoDep,
)
from src.courses.application.learning.dtos.progress import ModuleProgressResponse
from src.courses.domain.enrollment.entities import Member
from src.courses.domain.learning.entities import ModuleProgress
from src.iam.dependencies import CurrentIdentity
from src.shared.dependencies import DBSession
from src.shared.domain.exceptions import ForbiddenError


async def require_module_member(
    uid: UUID,
    identity: CurrentIdentity,
    module_repo: ModuleRepoDep,
    member_repo: MemberRepoDep,
) -> Member:
    ownership = await module_repo.read_course_ownership(uid)
    if ownership is None:
        raise NotFoundError("Module not found")

    course_id, _, version_id = ownership
    member = await member_repo.read_active_student_for_course(
        user_id=identity.id,
        course_id=course_id,
    )
    if member is None or member.course_version_id != version_id:
        raise ForbiddenError
    return member


RequireModuleMemberDep = Annotated[
    Member,
    Depends(require_module_member),
]


async def create(
    module_id: UUID,
    member: GetMemberDep,
    module_repo: ModuleRepoDep,
    repo: ModuleProgressRepoDep,
    course_progress_repo: CourseProgressRepoDep,
    session: DBSession,
) -> ModuleProgressResponse:
    ownership = await module_repo.read_course_ownership(module_id)
    if (
        ownership is None
        or ownership[0] != member.course_id
        or ownership[2] != member.course_version_id
    ):
        raise NotFoundError("Module not found in the student's program")

    course_progress = await course_progress_repo.get_by_member(
        member_id=member.id,
        resource_id=member.course_id,
    )
    if course_progress is None:
        raise NotFoundError("Course progress was not found")

    if await repo.exist_by_member(
        member_id=member.id,
        resource_id=module_id,
    ):
        raise AlreadyExistsError(f"Module progress for module {module_id} already exists")

    progress = ModuleProgress(
        course_progress_id=course_progress.id,
        module_id=module_id,
    )
    await repo.create(progress)
    await session.commit()

    return map_to_response(progress)


CreateModuleProgressDep = Annotated[
    ModuleProgressResponse,
    Depends(create),
]


def map_to_response(progress: ModuleProgress) -> ModuleProgressResponse:
    return ModuleProgressResponse.model_validate(
        progress,
        from_attributes=True,
    )
