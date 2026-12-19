# pyright: reportArgumentType=false, reportAttributeAccessIssue=false

from ddf.domain.vo import Email
from ddf.infra.database.sqlalchemy.repository import DataMapper

from src.courses.domain.enrollment.entities import Invitation, Member
from src.courses.domain.enrollment.vo import MemberRole

from .models import InvitationOrm, MemberOrm


class MemberMapper(DataMapper[Member, MemberOrm]):
    @staticmethod
    def from_model(model: MemberOrm) -> Member:
        return Member(
            id=model.id,
            created_at=model.created_at,
            updated_at=model.updated_at,
            role=MemberRole(model.role),
            course_id=model.course_id,
            user_id=model.user_id,
            course_version_id=model.course_version_id,
        )

    @staticmethod
    def to_model(entity: Member) -> MemberOrm:
        return MemberOrm(
            id=entity.id,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            role=entity.role.value,
            course_id=entity.course_id,
            user_id=entity.user_id,
            course_version_id=entity.course_version_id,
        )


class InvitationMapper(DataMapper[Invitation, InvitationOrm]):
    @staticmethod
    def from_model(model: InvitationOrm) -> Invitation:
        return Invitation(
            id=model.id,
            created_at=model.created_at,
            updated_at=model.updated_at,
            title=model.title,
            course_id=model.course_id,
            user_id=model.user_id,
            email=Email(model.email),
            token=model.token,
            invited_by=model.invited_by,
            role=MemberRole(model.role),
            expires_at=model.expires_at,
            used_at=model.used_at,
            is_used=model.is_used,
        )

    @staticmethod
    def to_model(entity: Invitation) -> InvitationOrm:
        return InvitationOrm(
            id=entity.id,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            title=entity.title,
            course_id=entity.course_id,
            user_id=entity.user_id,
            email=entity.email.value,
            token=entity.token,
            invited_by=entity.invited_by,
            role=entity.role.value,
            expires_at=entity.expires_at,
            used_at=entity.used_at,
            is_used=entity.is_used,
        )
