"""Opt-in concurrent invitation acceptance check on an isolated PostgreSQL schema."""

import asyncio
import os
from uuid import uuid4

import pytest
from ddf.application.events import EventDispatcher
from ddf.domain.vo import Email
from ddf.infra.database.sqlalchemy.base import Base
from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.courses.application.enrollment.services import InvitationService
from src.courses.domain.enrollment.entities import Invitation, Member
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.infra.catalog.database.models import CourseOrm, CourseVersionOrm
from src.courses.infra.catalog.database.repos.course import SqlCourseRepository
from src.courses.infra.catalog.database.repos.version import SqlCourseVersionRepository
from src.courses.infra.enrollment.database.mappers import InvitationMapper, MemberMapper
from src.courses.infra.enrollment.database.models import InvitationOrm, MemberOrm
from src.courses.infra.enrollment.database.repos.invitation import SqlInvitationRepository
from src.courses.infra.enrollment.database.repos.member import SqlMemberRepository
from src.iam.application.dtos import Identity, IdentityType

DATABASE_URL = os.environ.get("COURSE_VERSIONING_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set COURSE_VERSIONING_TEST_DATABASE_URL to an explicitly isolated PostgreSQL test database",
)


def test_two_concurrent_accepts_create_one_member_and_consume_invite_once():
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")

    async def run():
        url = make_url(DATABASE_URL)
        if (
            not url.database
            or not url.database.endswith("_test")
            or not url.drivername.startswith("postgresql+")
        ):
            raise AssertionError("Refusing non-test or non-async PostgreSQL database URL")
        schema = f"course_invite_{uuid4().hex}"
        engine = create_async_engine(DATABASE_URL)
        isolated = engine.execution_options(schema_translate_map={None: schema})
        created = False
        try:
            async with engine.begin() as connection:
                await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
            created = True
            async with isolated.begin() as connection:
                await connection.run_sync(
                    lambda sync: Base.metadata.create_all(
                        sync,
                        tables=[
                            CourseOrm.__table__,
                            CourseVersionOrm.__table__,
                            MemberOrm.__table__,
                            InvitationOrm.__table__,
                        ],
                    )
                )
            factory = async_sessionmaker(isolated, expire_on_commit=False)
            course_id, version_id, user_id, org_id = uuid4(), uuid4(), uuid4(), uuid4()
            token = "concurrent-invitation-token"
            async with factory() as session:
                session.add(
                    CourseOrm(
                        id=course_id,
                        creator_id=uuid4(),
                        organization_id=org_id,
                        visibility="public",
                        enrollment_mode="open",
                        published_version_id=None,
                    )
                )
                session.add(
                    CourseVersionOrm(
                        id=version_id,
                        course_id=course_id,
                        version=1,
                        title="Published v1",
                        description="",
                        difficulty="beginner",
                        tags=[],
                        image_url=None,
                        learning_objectives=[],
                        course_settings={},
                        assignment_settings={},
                        status="published",
                        changelog=None,
                        published_at=None,
                    )
                )
                await session.flush()
                course = await session.get(CourseOrm, course_id)
                course.published_version_id = version_id
                invite = Invitation.create(
                    title="Invite",
                    course_id=course_id,
                    email=Email("user@example.com"),
                    invited_by=uuid4(),
                    role=MemberRole.STUDENT,
                )
                invite.token = token
                session.add(SqlInvitationRepository(session).data_mapper.to_model(invite))
                await session.commit()

            identity = Identity(
                id=user_id,
                type=IdentityType.USER,
                organization_id=org_id,
                email=Email("user@example.com"),
            )

            async def accept(accept_token=token, accept_identity=identity):
                async with factory() as session:
                    await session.execute(text("SET LOCAL lock_timeout = '4s'"))
                    await session.execute(text("SET LOCAL statement_timeout = '6s'"))

                    async def publish(_events):
                        return None

                    service = InvitationService(
                        EventDispatcher(session, publish),
                        SqlInvitationRepository(session),
                        SqlCourseRepository(session),
                        SqlCourseVersionRepository(session),
                        SqlMemberRepository(session),
                        None,
                        None,
                        session,
                    )
                    try:
                        await service.accept(accept_token, accept_identity)
                        return "created"
                    except Exception as error:
                        from ddf.application.exceptions import AlreadyExistsError, NotFoundError

                        if isinstance(error, AlreadyExistsError):
                            return "already_exists_member"
                        if isinstance(error, NotFoundError):
                            return "invalid_invite"
                        raise

            results = await asyncio.wait_for(asyncio.gather(accept(), accept()), timeout=10)
            assert sorted(results) == ["created", "invalid_invite"]
            existing_user_id = uuid4()
            second_token = "existing-member-invitation-token"
            second_invitation = Invitation.create(
                title="Invite existing member",
                course_id=course_id,
                email=Email("existing@example.com"),
                invited_by=uuid4(),
                role=MemberRole.STUDENT,
            )
            second_invitation.token = second_token
            async with factory() as session:
                session.add(InvitationMapper.to_model(second_invitation))
                session.add(
                    MemberMapper.to_model(
                        Member(
                            role=MemberRole.STUDENT,
                            course_id=course_id,
                            course_version_id=version_id,
                            user_id=existing_user_id,
                        )
                    )
                )
                await session.commit()
            existing_identity = Identity(
                id=existing_user_id,
                type=IdentityType.USER,
                organization_id=org_id,
                email=Email("existing@example.com"),
            )
            assert await accept(second_token, existing_identity) == "already_exists_member"

            async with factory() as session:
                members = list(
                    (
                        await session.scalars(
                            select(MemberOrm).where(MemberOrm.course_id == course_id)
                        )
                    ).all()
                )
                saved_invite = await session.scalar(
                    select(InvitationOrm).where(InvitationOrm.token == token)
                )
                unconsumed = await session.scalar(
                    select(InvitationOrm).where(InvitationOrm.token == second_token)
                )
                new_member_rows = [row for row in members if row.user_id == user_id]
                existing_member_rows = [row for row in members if row.user_id == existing_user_id]
                assert len(members) == 2
                assert len(new_member_rows) == 1
                assert new_member_rows[0].course_version_id == version_id
                assert len(existing_member_rows) == 1
                assert existing_member_rows[0].course_version_id == version_id
                assert saved_invite is not None and saved_invite.is_used
                assert saved_invite.used_at is not None
                assert unconsumed is not None and not unconsumed.is_used
        finally:
            if created:
                async with engine.begin() as connection:
                    await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            await engine.dispose()

    asyncio.run(run())
