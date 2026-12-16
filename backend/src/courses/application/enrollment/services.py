# pyright: reportArgumentType=false
import logging
from uuid import UUID

from ddf.application.dtos import Page, Pagination
from ddf.application.events import EventDispatcher
from ddf.application.exceptions import (
    AlreadyExistsError,
    NotFoundError,
)
from ddf.application.utils import get_or_raise_not_found
from ddf.domain.exceptions import InvalidStateError
from ddf.domain.vo import Email
from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.application.catalog.repos import CourseRepository, CourseVersionRepository
from src.courses.application.enrollment.dtos import (
    InvitationCreateDTO,
    InvitationResponse,
    MemberResponse,
)
from src.courses.application.enrollment.policies import InviteCourseOptions
from src.courses.application.enrollment.repos import (
    IAMRepository,
    InvitationRepository,
    MemberRepository,
    OrganizationRepository,
)
from src.courses.domain.catalog.entities import Course
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.domain.enrollment.entities import Invitation, Member
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.domain.permissions.invitations import INVITE
from src.iam.application.dtos import Identity
from src.iam.application.dtos import InvitationCreate as IAMInvitationCreate
from src.iam.application.policies import authorize
from src.iam.domain.entities import Permission
from src.organization.application.dtos import InvitationCreate as OrganizationInvitationCreate
from src.shared.domain.exceptions import ForbiddenError

logger = logging.getLogger(__name__)


class InvitationService:
    def __init__(
        self,
        dispatcher: EventDispatcher,
        invitation_repo: InvitationRepository,
        course_repo: CourseRepository,
        version_repo: CourseVersionRepository,
        member_repo: MemberRepository,
        iam_repo: IAMRepository,
        organization_repo: OrganizationRepository,
        session: AsyncSession,
    ) -> None:
        self.dispatcher = dispatcher
        self.invitation_repo = invitation_repo
        self.course_repo = course_repo
        self.version_repo = version_repo
        self.member_repo = member_repo
        self.iam_repo = iam_repo
        self.organization_repo = organization_repo
        self.session = session

    async def _check_access(
        self,
        identity: Identity,
        permission: Permission,
        course_id: UUID,
        role: MemberRole,
    ) -> tuple[Course, Member | None]:
        course = await self.course_repo.read(course_id)
        member = await self.member_repo.read_with_course_id(identity.id, course_id)
        if course is None:
            raise NotFoundError
        authorize(
            identity,
            permission,
            InviteCourseOptions(
                creator_id=course.creator_id,
                organization_id=course.organization_id,
                member_role=(
                    MemberRole.TEACHER
                    if identity.id == course.creator_id and member is None
                    else member.role
                    if member is not None
                    else None
                ),
                assigned_role=role,
            ),
        )
        return course, member

    async def create(
        self,
        course_id: UUID,
        dto: InvitationCreateDTO,
        identity: Identity,
    ) -> InvitationResponse:
        """
        Создаёт приглашение + публикует событие для отправки на почту.
        """
        course, member = await self._check_access(
            identity,
            permission=INVITE,
            course_id=course_id,
            role=dto.role,
        )
        course = await self.course_repo.lock_for_update(course_id)
        if course is None:
            raise NotFoundError
        if course.archived_at is not None:
            raise InvalidStateError("Archived courses cannot issue invitations")
        if identity.organization_id != course.organization_id:
            raise ForbiddenError
        course, member = await self._check_access(identity, INVITE, course_id, dto.role)

        invitation = await self.invitation_repo.get_active(
            email=Email(dto.email),
            course_id=course_id,
        )
        if invitation is not None and invitation.role is not dto.role:
            raise InvalidStateError("An active invitation already exists with a different role")

        user = await self.iam_repo.get_user_by_email(dto.email)
        if user is not None:
            membership = await self.iam_repo.get_user_membership(
                organization_id=identity.organization_id,
                user_id=user.id,
            )
            if membership is None:
                await self.organization_repo(
                    dto=OrganizationInvitationCreate(
                        email=dto.email,
                        granted_roles=set(),
                    ),
                )
        else:
            await self.iam_repo.invite_user_in_system(
                dto=IAMInvitationCreate(email=dto.email, organization_id=identity.organization_id),
            )
        course_version = (
            await self.version_repo.read(course.published_version_id)
            if course.published_version_id is not None
            else await self.version_repo.working(course.id)
        )
        invitation_title = (
            course_version.title if course_version is not None else "Course invitation"
        )
        if invitation is None:
            logger.info("Invitation is not found for email - `%s`, start creating new", dto.email)
            invitation = Invitation.create(
                title=invitation_title,
                course_id=course.id,
                email=Email(dto.email),
                user_id=user.id if user else None,
                role=dto.role,
                invited_by=identity.id,
            )
            await self.invitation_repo.create(invitation)
        elif invitation.is_valid:
            invitation.invite()
        await self.dispatcher(invitation)
        return InvitationResponse.model_validate(invitation)

    async def accept(
        self,
        token: str,
        identity: Identity,
    ) -> MemberResponse:
        try:
            invitation = await self.invitation_repo.get_by_token(token)
            if invitation is None or not invitation.is_valid:
                raise NotFoundError(f"Invitation with token - '{token}' not found or invalid.")
            if identity.email != invitation.email:
                raise ForbiddenError

            course = await self.course_repo.lock_for_update(invitation.course_id)
            if course is None or course.archived_at is not None:
                raise InvalidStateError("Course is unavailable for new members")
            if identity.organization_id != course.organization_id:
                raise ForbiddenError
            invitation = await self.invitation_repo.get_by_token(token)
            if invitation is None or not invitation.is_valid or identity.email != invitation.email:
                raise NotFoundError(f"Invitation with token - '{token}' not found or invalid.")
            if await self.member_repo.exists(user_id=identity.id, course_id=invitation.course_id):
                raise AlreadyExistsError("User is already a member of the course.")

            course_version_id = None
            if invitation.role is MemberRole.STUDENT:
                if course.published_version_id is None:
                    raise InvalidStateError("Course has no published program")
                program = await self.version_repo.read_for_course(
                    course.id, course.published_version_id
                )
                if program is None or program.status is not CourseVersionStatus.PUBLISHED:
                    raise InvalidStateError("Course has no available published program")
                course_version_id = program.id

            member = await self.member_repo.create(
                Member(
                    role=invitation.role,
                    course_id=invitation.course_id,
                    course_version_id=course_version_id,
                    user_id=identity.id,
                )
            )
            invitation.mark_as_used()
            await self.invitation_repo.update(invitation)
            await self.dispatcher(member, invitation)
            return MemberResponse.model_validate(member)
        except BaseException:
            await self.session.rollback()
            raise

    async def get_course_invitations(
        self, course_id: UUID, identity: Identity, pagination: Pagination
    ) -> Page[InvitationResponse]:
        """
        Приглашения курса, которые ещё ждут ответа.
        """
        await self._check_access(
            identity,
            permission=INVITE,
            course_id=course_id,
            role=MemberRole.MODERATOR,
        )
        result = await self.invitation_repo.find_by_course(course_id, pagination)
        return result.map(InvitationResponse.model_validate)

    async def revoke_invitation(self, invitation_id: UUID, identity: Identity) -> None:
        """
        Отзыв ошибочно отправленного приглашения.
        """
        initial = await get_or_raise_not_found(
            self.invitation_repo.read, invitation_id, Invitation
        )
        await self._check_access(
            identity,
            permission=INVITE,
            course_id=initial.course_id,
            role=initial.role,
        )
        course = await self.course_repo.lock_for_update(initial.course_id)
        if course is None:
            raise NotFoundError
        invitation = await get_or_raise_not_found(
            self.invitation_repo.read, invitation_id, Invitation
        )
        if invitation.course_id != course.id:
            raise NotFoundError
        await self._check_access(
            identity,
            permission=INVITE,
            course_id=course.id,
            role=invitation.role,
        )
        if invitation.is_used:
            raise InvalidStateError("Invitation is already accepted and can't be revoked.")

        await self.invitation_repo.delete(invitation_id)
        await self.dispatcher(invitation)
        logger.info("Invitation deleted successfully")
