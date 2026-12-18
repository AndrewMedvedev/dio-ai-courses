# pyright: reportArgumentType=false
from typing import Annotated

from uuid import UUID

from ddf.application.exceptions import NotFoundError
from ddf.domain.models import Entity
from fastapi import Depends

from src.courses.api.dependencies.repos import (
    CourseRepoDep,
    CourseVersionRepoDep,
    InvitationRepoDep,
    MemberRepoDep,
)
from src.courses.application.catalog.repos.basic import BasicCourseRepository
from src.courses.application.enrollment.repos import IAMRepository, OrganizationRepository
from src.courses.application.enrollment.services import InvitationService
from src.courses.application.learning.repos import ProgressRepository
from src.courses.infra.enrollment.external_apis import IAMClient, invite_user_in_organization
from src.courses.infra.services import course_client
from src.iam.dependencies import CurrentIdentity
from src.shared.dependencies.database import DBSession, EventDispatcherDep


def get_iam_repo() -> IAMRepository:
    return IAMClient(course_client)


IAMRepoDep = Annotated[IAMRepository, Depends(get_iam_repo)]


def get_organization_repo() -> OrganizationRepository:
    return invite_user_in_organization


OrganizationRepoDep = Annotated[OrganizationRepository, Depends(get_organization_repo)]


def get_invitation_service(
    invitation_repo: InvitationRepoDep,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
    member_repo: MemberRepoDep,
    dispatcher: EventDispatcherDep,
    iam_repo: IAMRepoDep,
    organization_repo: OrganizationRepoDep,
    session: DBSession,
) -> InvitationService:
    return InvitationService(
        invitation_repo=invitation_repo,
        dispatcher=dispatcher,
        course_repo=course_repo,
        version_repo=version_repo,
        member_repo=member_repo,
        iam_repo=iam_repo,
        organization_repo=organization_repo,
        session=session,
    )


async def get_progress[ProgressT: Entity](
    *,
    member_id: UUID,
    resource_id: UUID,
    repo: ProgressRepository[ProgressT],
) -> ProgressT:
    progress = await repo.get_by_member(
        member_id=member_id,
        resource_id=resource_id,
    )
    if progress is None:
        raise NotFoundError("Progress was not found")
    return progress


async def get_basic_info(repo: BasicCourseRepository, uid: UUID):
    result = await repo.get_by_id_basic_info(uid)
    if result is None:
        raise NotFoundError
    return result


async def get_identity_id(identity: CurrentIdentity) -> str:
    return str(identity.id)


InvitationServiceDep = Annotated[InvitationService, Depends(get_invitation_service)]
