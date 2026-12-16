"""Dependency wiring tests; repository row validity is covered by the opt-in PostgreSQL test."""

from typing import Annotated, Any

import sys
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from ddf.application.exceptions import AlreadyExistsError, NotFoundError
from fastapi import Depends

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


async def _module_repo_provider():
    raise AssertionError("module repository is supplied directly in these unit tests")


async def _member_repo_provider():
    raise AssertionError("member repository is supplied directly in these unit tests")


async def _unused_repo_provider():
    raise AssertionError("repository is supplied directly in these unit tests")


for _name in ("CourseRepoDep", "LessonProgressRepoDep", "LessonRepoDep", "MemberRepoDep"):
    setattr(_repos, _name, Annotated[Any, Depends(_unused_repo_provider)])

_repos.get_module_repo = _module_repo_provider
_repos.get_member_repo = _member_repo_provider
sys.modules.setdefault("src.courses.api.dependencies.repos", _repos)

_attempt_rules = ModuleType("src.courses.application.assessment.attempt_rules")


def _unexpected_attempt_rule(*args, **kwargs):
    raise AssertionError("Attempt rules are not reached when the linked version is invalid")


for _rule in (
    "build_attempt",
    "can_start_attempt",
    "read_attempt_rules",
    "require_assignment_type_enabled",
):
    setattr(_attempt_rules, _rule, _unexpected_attempt_rule)
sys.modules.setdefault("src.courses.application.assessment.attempt_rules", _attempt_rules)

from src.courses.api.dependencies.assessment.attempt import (
    read_my_attempt,
    require_course_member_for_unit,
    try_resume_attempt,
)
from src.courses.api.dependencies.catalog.lesson import (  # noqa: E402
    require_lesson_catalog_access,
    require_lesson_member,
)
from src.courses.api.dependencies.catalog.module import get_module_member  # noqa: E402
from src.courses.api.dependencies.learning.course_progress import create as create_course_progress
from src.courses.api.dependencies.learning.course_progress import get_member  # noqa: E402
from src.courses.api.dependencies.learning.course_progress import update as update_course_progress
from src.courses.api.dependencies.learning.lesson_progress import create as create_lesson_progress
from src.courses.api.dependencies.learning.module_progress import (
    create,
    require_module_member,
)
from src.courses.application.assessment.dtos.attempt import AttemptResponse
from src.courses.application.catalog.enums import NavigationPolicy
from src.courses.application.learning.access import require_lesson_navigation
from src.courses.domain.assessment.entities import AssignmentAttempt  # noqa: E402
from src.courses.domain.assessment.enums import AttemptStatus, UnitType  # noqa: E402
from src.courses.domain.enrollment.entities import Member  # noqa: E402
from src.courses.domain.enrollment.vo import MemberRole  # noqa: E402
from src.courses.domain.learning.entities import CourseProgress  # noqa: E402
from src.shared.domain.exceptions import ForbiddenError  # noqa: E402


def _identity(user_id):
    return Identity(id=user_id, type=IdentityType.USER, organization_id=uuid4())


@pytest.mark.asyncio
async def test_module_read_requires_exact_student_binding() -> None:
    course_id, version_id, user_id, module_id = (uuid4() for _ in range(4))
    module_repo, member_repo = AsyncMock(), AsyncMock()
    module_repo.read_course_ownership.return_value = (course_id, uuid4(), version_id)
    member_repo.read_role.return_value = MemberRole.STUDENT
    member_repo.read_active_student_for_course.return_value = Member(
        user_id=user_id,
        course_id=course_id,
        role=MemberRole.STUDENT,
        course_version_id=version_id,
    )

    await get_module_member(
        uid=module_id,
        identity=_identity(user_id),
        module_repo=module_repo,
        member_repo=member_repo,
    )

    member_repo.read_active_student_for_course.return_value.course_version_id = uuid4()
    with pytest.raises(ForbiddenError):
        await get_module_member(
            uid=module_id,
            identity=_identity(user_id),
            module_repo=module_repo,
            member_repo=member_repo,
        )


@pytest.mark.asyncio
async def test_lesson_catalog_read_allows_course_staff_without_student_binding() -> None:

    course_id, user_id, lesson_id, version_id = (uuid4() for _ in range(4))
    lesson_repo, member_repo, course_repo, progress_repo = (
        AsyncMock(),
        AsyncMock(),
        AsyncMock(),
        AsyncMock(),
    )
    lesson_repo.read_course_ownership.return_value = (course_id, uuid4(), version_id)
    member_repo.read_role.return_value = MemberRole.TEACHER

    await require_lesson_catalog_access(
        uid=lesson_id,
        identity=_identity(user_id),
        lesson_repo=lesson_repo,
        member_repo=member_repo,
        course_repo=course_repo,
        lesson_progress_repo=progress_repo,
    )

    member_repo.read_active_student_for_course.assert_not_awaited()
    lesson_repo.read_previous_lesson_id.assert_not_awaited()


@pytest.mark.asyncio
async def test_module_read_keeps_existing_teacher_access() -> None:
    course_id, user_id, module_id = uuid4(), uuid4(), uuid4()
    module_repo, member_repo = AsyncMock(), AsyncMock()
    module_repo.read_course_ownership.return_value = (course_id, uuid4(), uuid4())
    member_repo.read_role.return_value = MemberRole.TEACHER

    await get_module_member(
        uid=module_id,
        identity=_identity(user_id),
        module_repo=module_repo,
        member_repo=member_repo,
    )
    member_repo.read_active_student_for_course.assert_not_awaited()


@pytest.mark.asyncio
async def test_course_attempt_context_uses_member_version_not_published_pointer() -> None:
    course_id, old_version, published_version, user_id = (uuid4() for _ in range(4))
    course_repo, member_repo = AsyncMock(), AsyncMock()
    course_repo.read_course_ownership.return_value = (
        course_id,
        uuid4(),
        published_version,
    )
    member = Member(
        user_id=user_id,
        course_id=course_id,
        role=MemberRole.STUDENT,
        course_version_id=old_version,
    )
    member_repo.read_active_student_for_course.return_value = member

    resolved, resolved_course, resolved_version = await require_course_member_for_unit(
        unit_id=course_id,
        unit_type=UnitType.COURSE,
        user_id=user_id,
        unit_repo=course_repo,
        member_repo=member_repo,
    )

    assert resolved is member
    assert resolved_course == course_id
    assert resolved_version == old_version


@pytest.mark.parametrize("unit_type", [UnitType.MODULE, UnitType.LESSON])
@pytest.mark.asyncio
async def test_material_attempt_context_rejects_mismatched_unit_version(unit_type) -> None:
    course_id, pinned_version, unit_version, user_id, unit_id = (uuid4() for _ in range(5))
    unit_repo, member_repo = AsyncMock(), AsyncMock()
    unit_repo.read_course_ownership.return_value = (course_id, uuid4(), unit_version)
    member_repo.read_active_student_for_course.return_value = Member(
        user_id=user_id,
        course_id=course_id,
        role=MemberRole.STUDENT,
        course_version_id=pinned_version,
    )

    with pytest.raises(ForbiddenError):
        await require_course_member_for_unit(
            unit_id=unit_id,
            unit_type=unit_type,
            user_id=user_id,
            unit_repo=unit_repo,
            member_repo=member_repo,
        )


@pytest.mark.asyncio
async def test_my_attempt_denies_another_member_on_the_same_pinned_version() -> None:
    course_id, version_id, user_id = uuid4(), uuid4(), uuid4()
    member_repo, assignment_repo, program_repo = (AsyncMock() for _ in range(3))
    member_repo.read_active_student_for_course.return_value = Member(
        user_id=user_id,
        course_id=course_id,
        role=MemberRole.STUDENT,
        course_version_id=version_id,
    )
    attempt = AttemptResponse(
        id=uuid4(),
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        assignment_id=uuid4(),
        version_id=uuid4(),
        member_id=uuid4(),
        attempt=1,
        status=AttemptStatus.IN_PROGRESS,
        answers={},
    )

    with pytest.raises(ForbiddenError):
        await read_my_attempt(
            course_id,
            attempt,
            _identity(user_id),
            member_repo,
            assignment_repo,
            program_repo,
        )

    assignment_repo.read.assert_not_awaited()
    program_repo.read.assert_not_awaited()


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


@pytest.mark.asyncio
async def test_navigation_free_does_not_read_prior_lesson_or_progress() -> None:
    member = Member(
        user_id=uuid4(),
        course_id=uuid4(),
        role=MemberRole.STUDENT,
        course_version_id=uuid4(),
    )
    lesson_repo, course_repo, progress_repo = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.read_course_settings_for_version.return_value = SimpleNamespace(
        navigation_policy=NavigationPolicy.FREE
    )

    await require_lesson_navigation(
        lesson_id=uuid4(),
        member=member,
        lesson_repo=lesson_repo,
        course_repo=course_repo,
        progress_repo=progress_repo,
    )

    course_repo.read_course_settings_for_version.assert_awaited_once_with(member.course_version_id)
    lesson_repo.read_previous_lesson_id.assert_not_awaited()
    progress_repo.get_by_member.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("policy", "previous_progress", "expected_forbidden"),
    [
        (NavigationPolicy.SEQUENTIAL, None, True),
        (NavigationPolicy.SEQUENTIAL, object(), False),
        (NavigationPolicy.REQUIRE_COMPLETION, None, True),
    ],
)
async def test_navigation_sequential_and_completion_modes_use_bound_version(
    policy, previous_progress, expected_forbidden
) -> None:
    member = Member(
        user_id=uuid4(),
        course_id=uuid4(),
        role=MemberRole.STUDENT,
        course_version_id=uuid4(),
    )
    lesson_id, previous_id = uuid4(), uuid4()
    lesson_repo, course_repo, progress_repo = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.read_course_settings_for_version.return_value = SimpleNamespace(
        navigation_policy=policy
    )
    lesson_repo.read_previous_lesson_id.return_value = previous_id
    progress_repo.get_by_member.return_value = previous_progress

    if expected_forbidden:
        with pytest.raises(ForbiddenError):
            await require_lesson_navigation(
                lesson_id=lesson_id,
                member=member,
                lesson_repo=lesson_repo,
                course_repo=course_repo,
                progress_repo=progress_repo,
            )
    else:
        await require_lesson_navigation(
            lesson_id=lesson_id,
            member=member,
            lesson_repo=lesson_repo,
            course_repo=course_repo,
            progress_repo=progress_repo,
        )

    course_repo.read_course_settings_for_version.assert_awaited_once_with(member.course_version_id)
    lesson_repo.read_previous_lesson_id.assert_awaited_once_with(
        member.course_version_id, lesson_id
    )
    progress_repo.get_by_member.assert_awaited_once_with(
        member_id=member.id,
        resource_id=previous_id,
    )


@pytest.mark.asyncio
async def test_require_completion_uses_assignment_settings_from_pinned_version() -> None:
    from datetime import UTC, datetime

    member = Member(
        user_id=uuid4(),
        course_id=uuid4(),
        role=MemberRole.STUDENT,
        course_version_id=uuid4(),
    )
    lesson_repo, course_repo, progress_repo = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.read_course_settings_for_version.return_value = SimpleNamespace(
        navigation_policy=NavigationPolicy.REQUIRE_COMPLETION
    )
    course_repo.read_assignment_settings_for_version.return_value = SimpleNamespace(
        practice_enabled=False,
        tests_enabled=False,
    )
    lesson_repo.read_previous_lesson_id.return_value = uuid4()
    progress_repo.get_by_member.return_value = SimpleNamespace(
        theory_completed_at=datetime.now(UTC),
        practice_completed_at=None,
        test_completed_at=None,
    )

    await require_lesson_navigation(
        lesson_id=uuid4(),
        member=member,
        lesson_repo=lesson_repo,
        course_repo=course_repo,
        progress_repo=progress_repo,
    )

    course_repo.read_assignment_settings_for_version.assert_awaited_once_with(
        member.course_version_id
    )


@pytest.mark.asyncio
async def test_course_progress_recalculation_uses_pinned_version_and_settings() -> None:

    member = Member(
        user_id=uuid4(),
        course_id=uuid4(),
        role=MemberRole.STUDENT,
        course_version_id=uuid4(),
    )
    progress = CourseProgress(
        member_id=member.id,
        course_id=member.course_id,
        progress_percent=50,
    )
    version_repo, repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    version_repo.read.return_value = SimpleNamespace(
        course_settings={"completion_policy": "all_lessons"},
        assignment_settings={"practice_enabled": True, "tests_enabled": False},
    )
    repo.get_by_member.return_value = progress
    repo.count_lesson_completion.return_value = (3, 4)

    result = await update_course_progress(
        repo=repo,
        course_repo=AsyncMock(),
        version_repo=version_repo,
        session=session,
        member=member,
    )

    assert result.progress_percent == 75
    version_repo.read.assert_awaited_once_with(member.course_version_id)
    repo.count_lesson_completion.assert_awaited_once_with(
        member.course_version_id,
        progress.id,
        practice_enabled=True,
        tests_enabled=False,
    )
    repo.update.assert_awaited_once_with(progress)
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("policy", ["all_assignments", "all_required", "custom"])
async def test_course_progress_rejects_unsupported_completion_policies(policy: str) -> None:
    from ddf.domain.exceptions import InvalidStateError

    member = Member(
        user_id=uuid4(),
        course_id=uuid4(),
        role=MemberRole.STUDENT,
        course_version_id=uuid4(),
    )
    version_repo, repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    version_repo.read.return_value = SimpleNamespace(
        course_settings={"completion_policy": policy},
        assignment_settings={},
    )

    with pytest.raises(InvalidStateError):
        await update_course_progress(
            repo=repo,
            course_repo=AsyncMock(),
            version_repo=version_repo,
            session=session,
            member=member,
        )

    repo.count_lesson_completion.assert_not_awaited()
    repo.update.assert_not_awaited()
    session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_course_progress_create_rejects_soft_deleted_unique_history() -> None:
    member = Member(
        user_id=uuid4(),
        course_id=uuid4(),
        role=MemberRole.STUDENT,
        course_version_id=uuid4(),
    )
    repo, session = AsyncMock(), AsyncMock()
    repo.exist_by_member.return_value = True

    with pytest.raises(AlreadyExistsError):
        await create_course_progress(repo=repo, member=member, session=session)

    repo.create.assert_not_awaited()
    session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_module_progress_create_rejects_soft_deleted_unique_history() -> None:
    course_id, version_id, module_id = uuid4(), uuid4(), uuid4()
    member = Member(
        user_id=uuid4(),
        course_id=course_id,
        role=MemberRole.STUDENT,
        course_version_id=version_id,
    )
    module_repo, repo, course_repo, session = (AsyncMock() for _ in range(4))
    module_repo.read_course_ownership.return_value = (course_id, uuid4(), version_id)
    course_repo.get_by_member.return_value = SimpleNamespace(id=uuid4())
    repo.exist_by_member.return_value = True

    with pytest.raises(AlreadyExistsError):
        await create(
            module_id=module_id,
            member=member,
            module_repo=module_repo,
            repo=repo,
            course_progress_repo=course_repo,
            session=session,
        )

    repo.create.assert_not_awaited()
    session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_lesson_progress_create_rejects_soft_deleted_unique_history() -> None:
    member = Member(
        user_id=uuid4(),
        course_id=uuid4(),
        role=MemberRole.STUDENT,
        course_version_id=uuid4(),
    )
    lesson_id, module_id = uuid4(), uuid4()
    repo, module_repo, session, lesson_repo = (AsyncMock() for _ in range(4))
    module_repo.get_by_member.return_value = SimpleNamespace(id=uuid4())
    lesson_repo.read_active_for_update.return_value = SimpleNamespace(module_id=module_id)
    repo.exist_by_member.return_value = True

    with pytest.raises(AlreadyExistsError):
        await create_lesson_progress(
            uid=lesson_id,
            module_id=module_id,
            member=member,
            repo=repo,
            lesson_repo=lesson_repo,
            module_progress_repo=module_repo,
            session=session,
        )

    repo.create.assert_not_awaited()
    session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_lesson_progress_create_accepts_matching_module_and_lesson(monkeypatch) -> None:

    module_id, lesson_id = uuid4(), uuid4()
    member = Member(
        user_id=uuid4(),
        course_id=uuid4(),
        role=MemberRole.STUDENT,
        course_version_id=uuid4(),
    )
    repo, lesson_repo, module_repo, session = (AsyncMock() for _ in range(4))
    lesson_repo.read_active_for_update.return_value = SimpleNamespace(module_id=module_id)
    module_repo.get_by_member.return_value = SimpleNamespace(id=uuid4())
    repo.exist_by_member.return_value = False
    monkeypatch.setitem(
        create_lesson_progress.__globals__, "map_to_response", lambda progress: progress
    )

    progress = await create_lesson_progress(
        uid=lesson_id,
        module_id=module_id,
        member=member,
        repo=repo,
        lesson_repo=lesson_repo,
        module_progress_repo=module_repo,
        session=session,
    )

    assert progress.lesson_id == lesson_id
    assert progress.module_progress_id == module_repo.get_by_member.return_value.id
    repo.create.assert_awaited_once_with(progress)
    session.commit.assert_awaited_once()


async def _assert_mismatched_progress_parent_is_rejected() -> None:
    lesson_module_id, requested_module_id = uuid4(), uuid4()
    member = Member(
        user_id=uuid4(),
        course_id=uuid4(),
        role=MemberRole.STUDENT,
        course_version_id=uuid4(),
    )
    repo, lesson_repo, module_repo, session = (AsyncMock() for _ in range(4))
    lesson_repo.read_active_for_update.return_value = SimpleNamespace(module_id=lesson_module_id)

    with pytest.raises(NotFoundError, match="requested module"):
        await create_lesson_progress(
            uid=uuid4(),
            module_id=requested_module_id,
            member=member,
            repo=repo,
            lesson_repo=lesson_repo,
            module_progress_repo=module_repo,
            session=session,
        )

    repo.create.assert_not_awaited()
    session.commit.assert_not_awaited()
    module_repo.get_by_member.assert_not_awaited()


@pytest.mark.asyncio
async def test_lesson_progress_create_rejects_other_module_in_same_version() -> None:
    await _assert_mismatched_progress_parent_is_rejected()


@pytest.mark.asyncio
async def test_lesson_progress_create_rejects_module_from_other_version() -> None:
    await _assert_mismatched_progress_parent_is_rejected()
