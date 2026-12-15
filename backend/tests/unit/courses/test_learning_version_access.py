"""Dependency wiring tests; repository row validity is covered by the opt-in PostgreSQL test."""

import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from ddf.application.exceptions import NotFoundError

from src.iam.application.dtos import Identity, IdentityType

_SOURCE_ROOT = Path(__file__).resolve().parents[3] / "src"
for _name, _path in (
    ("src.courses.api", _SOURCE_ROOT / "courses" / "api"),
    ("src.courses.api.dependencies", _SOURCE_ROOT / "courses" / "api" / "dependencies"),
    (
        "src.courses.api.dependencies.catalog",
        _SOURCE_ROOT / "courses" / "api" / "dependencies" / "catalog",
    ),
    (
        "src.courses.api.dependencies.learning",
        _SOURCE_ROOT / "courses" / "api" / "dependencies" / "learning",
    ),
    (
        "src.courses.api.dependencies.assessment",
        _SOURCE_ROOT / "courses" / "api" / "dependencies" / "assessment",
    ),
):
    if _name not in sys.modules:
        _package = ModuleType(_name)
        _package.__path__ = [str(_path)]
        _package.__package__ = _name
        sys.modules[_name] = _package

_repos = ModuleType("src.courses.api.dependencies.repos")
for _dependency_name in (
    "CourseRepoDep",
    "CourseProgressRepoDep",
    "CourseVersionRepoDep",
    "LessonProgressRepoDep",
    "LessonRepoDep",
    "MemberRepoDep",
    "ModuleProgressRepoDep",
    "ModuleRepoDep",
    "AssignmentRepoDep",
    "AttemptRepoDep",
    "UnitRepoDep",
    "VersionRepoDep",
):
    setattr(_repos, _dependency_name, object())
sys.modules.setdefault("src.courses.api.dependencies.repos", _repos)

_attempt_rules = ModuleType("src.courses.application.assessment.attempt_rules")


def _unexpected_attempt_rule(*args, **kwargs):
    raise AssertionError("Attempt rules are not reached when the linked version is invalid")


for _rule in ("build_attempt", "read_attempt_rules", "require_assignment_type_enabled"):
    setattr(_attempt_rules, _rule, _unexpected_attempt_rule)
sys.modules.setdefault("src.courses.application.assessment.attempt_rules", _attempt_rules)

from src.courses.api.dependencies.assessment.attempt import try_resume_attempt  # noqa: E402
from src.courses.api.dependencies.catalog.lesson import require_lesson_member  # noqa: E402
from src.courses.api.dependencies.learning.course_progress import get_member  # noqa: E402
from src.courses.api.dependencies.learning.module_progress import (  # noqa: E402
    create,
    require_module_member,
)
from src.courses.domain.assessment.entities import AssignmentAttempt  # noqa: E402
from src.courses.domain.assessment.enums import AttemptStatus  # noqa: E402
from src.courses.domain.enrollment.entities import Member  # noqa: E402
from src.courses.domain.enrollment.vo import MemberRole  # noqa: E402
from src.shared.domain.exceptions import ForbiddenError  # noqa: E402


def _identity(user_id):
    return Identity(id=user_id, type=IdentityType.USER, organization_id=uuid4())


@pytest.mark.asyncio
async def test_attempt_resume_requires_version_belonging_to_attempt_assignment() -> None:
    attempt = AssignmentAttempt(
        assignment_id=uuid4(),
        version_id=uuid4(),
        member_id=uuid4(),
        attempt=1,
        status=AttemptStatus.IN_PROGRESS,
    )
    version_repo = AsyncMock()
    version_repo.read_with_assignment_id.return_value = None

    with pytest.raises(NotFoundError, match="version for the attempt"):
        await try_resume_attempt(attempt, version_repo)
    version_repo.read_with_assignment_id.assert_awaited_once_with(
        attempt.assignment_id,
        attempt.version_id,
    )
    version_repo.read.assert_not_awaited()


@pytest.mark.asyncio
async def test_lesson_dependency_checks_exact_student_version_and_owner() -> None:
    course_id, version_id, user_id, lesson_id = (uuid4() for _ in range(4))
    lesson_repo = AsyncMock()
    lesson_repo.read_course_ownership.return_value = (course_id, uuid4(), version_id)
    member = Member(
        user_id=user_id,
        course_id=course_id,
        role=MemberRole.STUDENT,
        course_version_id=version_id,
    )
    member_repo = AsyncMock()
    member_repo.read_active_student_for_course.return_value = member

    assert (
        await require_lesson_member(
            uid=lesson_id,
            identity=_identity(user_id),
            lesson_repo=lesson_repo,
            member_repo=member_repo,
        )
        is member
    )
    member_repo.read_active_student_for_course.assert_awaited_once_with(
        user_id=user_id,
        course_id=course_id,
    )

    member_repo.read_active_student_for_course.return_value = Member(
        user_id=user_id,
        course_id=course_id,
        role=MemberRole.STUDENT,
        course_version_id=uuid4(),
    )
    with pytest.raises(ForbiddenError):
        await require_lesson_member(
            uid=lesson_id,
            identity=_identity(user_id),
            lesson_repo=lesson_repo,
            member_repo=member_repo,
        )


@pytest.mark.asyncio
async def test_lesson_dependency_rejects_missing_or_invalid_member_binding() -> None:
    course_id, version_id, user_id, lesson_id = (uuid4() for _ in range(4))
    lesson_repo = AsyncMock()
    lesson_repo.read_course_ownership.return_value = (course_id, uuid4(), version_id)
    member_repo = AsyncMock()
    member_repo.read_active_student_for_course.return_value = None

    with pytest.raises(ForbiddenError):
        await require_lesson_member(
            uid=lesson_id,
            identity=_identity(user_id),
            lesson_repo=lesson_repo,
            member_repo=member_repo,
        )


@pytest.mark.asyncio
async def test_module_dependency_rejects_unrelated_course_version() -> None:
    course_id, version_id, user_id, module_id = (uuid4() for _ in range(4))
    module_repo = AsyncMock()
    module_repo.read_course_ownership.return_value = (course_id, uuid4(), version_id)
    member_repo = AsyncMock()
    member_repo.read_active_student_for_course.return_value = Member(
        user_id=user_id,
        course_id=course_id,
        role=MemberRole.STUDENT,
        course_version_id=uuid4(),
    )

    with pytest.raises(ForbiddenError):
        await require_module_member(
            uid=module_id,
            identity=_identity(user_id),
            module_repo=module_repo,
            member_repo=member_repo,
        )


@pytest.mark.asyncio
async def test_module_progress_creation_rejects_other_version_without_write() -> None:
    course_id, member_id, version_id, other_version_id, module_id = (uuid4() for _ in range(5))
    member = Member(
        id=member_id,
        user_id=uuid4(),
        course_id=course_id,
        role=MemberRole.STUDENT,
        course_version_id=version_id,
    )
    module_repo = AsyncMock()
    module_repo.read_course_ownership.return_value = (course_id, uuid4(), other_version_id)
    progress_repo, session = AsyncMock(), AsyncMock()

    with pytest.raises(NotFoundError, match="student's program"):
        await create(
            module_id=module_id,
            member=member,
            module_repo=module_repo,
            repo=progress_repo,
            course_progress_repo=AsyncMock(),
            session=session,
        )
    progress_repo.create.assert_not_awaited()
    session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_course_member_dependency_rejects_missing_active_student_without_fallback() -> None:
    user_id, course_id = uuid4(), uuid4()
    member_repo = AsyncMock()
    member_repo.read_active_student_for_course.return_value = None

    with pytest.raises(NotFoundError, match="Active student program"):
        await get_member(
            uid=course_id,
            identity=_identity(user_id),
            member_repo=member_repo,
        )
    member_repo.read_active_student_for_course.assert_awaited_once_with(
        user_id=user_id,
        course_id=course_id,
    )
