"""Assignment lifecycle tests with real handlers and an isolated API package namespace."""

from __future__ import annotations

from typing import Annotated, Any

import asyncio
import sys
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from ddf.application.events import EventDispatcher
from ddf.application.exceptions import NotFoundError
from ddf.domain.exceptions import InvalidStateError
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

_SRC = Path(__file__).resolve().parents[3] / "src"


def _namespace(name: str, relative_path: str) -> ModuleType:
    module = ModuleType(name)
    module.__path__ = [str(_SRC / relative_path)]
    module.__package__ = name
    sys.modules[name] = module
    return module


async def _provider():
    raise AssertionError("HTTP test must override repository providers")


async def _course_provider():
    raise AssertionError("override course repository")


async def _program_provider():
    raise AssertionError("override program repository")


async def _assignment_provider():
    raise AssertionError("override assignment repository")


async def _attempt_provider():
    raise AssertionError("override attempt repository")


async def _evaluation_provider():
    raise AssertionError("override evaluation repository")


async def _lesson_progress_provider():
    raise AssertionError("override lesson progress repository")


async def _version_provider():
    raise AssertionError("override assignment version repository")


async def _module_provider():
    raise AssertionError("override module repository")


async def _lesson_provider():
    raise AssertionError("override lesson repository")


async def _member_provider():
    raise AssertionError("override member repository")


async def _unit_provider():
    raise AssertionError("override unit repository")


async def _session_provider():
    raise AssertionError("override session")


def _install_isolated_imports():
    previous_src_modules = {
        name: module
        for name, module in sys.modules.items()
        if name == "src" or name.startswith("src.")
    }
    if "src" not in sys.modules:
        _namespace("src", "")
    _namespace("src.courses.api", "courses/api")
    _namespace("src.courses.api.dependencies", "courses/api/dependencies")
    _namespace("src.courses.api.dependencies.assessment", "courses/api/dependencies/assessment")
    _namespace("src.courses.api.assessment", "courses/api/assessment")
    _namespace("src.courses.api.assessment.v1", "courses/api/assessment/v1")

    from unittest.mock import AsyncMock

    fake_broker = SimpleNamespace(publish=AsyncMock())
    fake_router = SimpleNamespace(subscriber=lambda **kwargs: lambda handler: handler)
    fake_rabbit = ModuleType("src.core.rabbit")
    fake_rabbit.broker = fake_broker
    fake_rabbit.events_exchange = object()
    fake_rabbit.router = fake_router
    sys.modules[fake_rabbit.__name__] = fake_rabbit
    fake_ai = ModuleType("src.courses.ai.external_agents.assignmenter")
    fake_ai.evaluate = AsyncMock()
    for name in ("src.courses.ai", "src.courses.ai.external_agents"):
        package = ModuleType(name)
        package.__path__ = []
        sys.modules[name] = package
    sys.modules[fake_ai.__name__] = fake_ai

    repos = ModuleType("src.courses.api.dependencies.repos")
    repos.get_course_repo = _course_provider
    repos.get_unit_repo = _unit_provider
    from fastapi import Depends as Dependency

    for alias, provider in (
        ("AssignmentRepoDep", _assignment_provider),
        ("AttemptRepoDep", _attempt_provider),
        ("EvaluationRepoDep", _evaluation_provider),
        ("LessonProgressRepoDep", _lesson_progress_provider),
        ("CourseRepoDep", _course_provider),
        ("CourseVersionRepoDep", _program_provider),
        ("LessonRepoDep", _lesson_provider),
        ("MemberRepoDep", _member_provider),
        ("ModuleRepoDep", _module_provider),
        ("UnitRepoDep", _unit_provider),
        ("VersionRepoDep", _version_provider),
    ):
        setattr(repos, alias, Annotated[Any, Dependency(provider)])
    sys.modules[repos.__name__] = repos

    from sqlalchemy.ext.asyncio import AsyncSession

    shared = ModuleType("src.shared.dependencies")
    shared.DBSession = Annotated[AsyncSession, Dependency(_session_provider)]
    shared.EventDispatcherDep = Annotated[Any, Dependency(_session_provider)]
    sys.modules[shared.__name__] = shared
    shared_database = ModuleType("src.shared.dependencies.database")
    shared_database.EventDispatcherDep = Annotated[Any, Dependency(_session_provider)]
    sys.modules[shared_database.__name__] = shared_database

    from src.courses.api.assessment.v1.assignment import router as assignment_router
    from src.courses.api.assessment.v1.attempt import router as attempt_router
    from src.courses.api.assessment.v1.broker import on_attempt_submitted
    from src.courses.api.assessment.v1.evaluation import router as evaluation_router
    from src.courses.api.assessment.v1.version import router as version_router
    from src.courses.api.dependencies.assessment.assignment import (
        change_status,
        create,
        create_revision,
    )
    from src.courses.api.dependencies.assessment.attempt import (
        read_attempt,
        read_my_attempt,
        read_my_unit_attempts,
        require_attempt_context,
        send_for_check,
        start_attempt,
    )
    from src.courses.api.dependencies.assessment.evaluation import (
        check_attempt_for_evaluation,
        create_evaluation,
        read_evaluation,
        read_evaluations,
        read_my_attempt_evaluations,
        require_teacher_attempt_course,
        update_evaluation,
    )
    from src.courses.api.dependencies.assessment.version import (
        read_student_version,
        read_teacher_version,
    )
    from src.iam.dependencies.identity import get_current_identity
    from src.shared.api.exception_handler import setup_exception_handlers

    imports = (
        create,
        create_revision,
        change_status,
        read_student_version,
        read_teacher_version,
        read_attempt,
        read_my_attempt,
        read_my_unit_attempts,
        check_attempt_for_evaluation,
        create_evaluation,
        read_evaluation,
        read_evaluations,
        read_my_attempt_evaluations,
        require_teacher_attempt_course,
        update_evaluation,
        require_attempt_context,
        start_attempt,
        send_for_check,
        on_attempt_submitted,
        fake_broker,
        fake_ai.evaluate,
        assignment_router,
        attempt_router,
        version_router,
        evaluation_router,
        get_current_identity,
        setup_exception_handlers,
        {
            _course_provider,
            _program_provider,
            _assignment_provider,
            _attempt_provider,
            _evaluation_provider,
            _lesson_progress_provider,
            _version_provider,
            _module_provider,
            _lesson_provider,
            _member_provider,
            _unit_provider,
            _session_provider,
        },
    )
    isolated_modules = {
        name: module
        for name, module in sys.modules.items()
        if (name == "src" or name.startswith("src."))
        and not name.startswith("src.courses.api")
        and name != "src.shared.dependencies"
    }
    for name in tuple(sys.modules):
        if name == "src" or name.startswith("src."):
            sys.modules.pop(name, None)
    sys.modules.update(previous_src_modules)
    sys.modules.update(isolated_modules)
    return imports


(
    create,
    create_revision,
    change_status,
    read_student_version,
    read_teacher_version,
    read_attempt,
    read_my_attempt,
    read_my_unit_attempts,
    check_attempt_for_evaluation,
    create_evaluation,
    read_evaluation,
    read_evaluations,
    read_my_attempt_evaluations,
    require_teacher_attempt_course,
    update_evaluation,
    require_attempt_context,
    start_attempt,
    send_for_check,
    on_attempt_submitted,
    event_broker,
    mock_evaluate,
    assignment_router,
    attempt_router,
    version_router,
    evaluation_router,
    get_current_identity,
    setup_exception_handlers,
    HTTP_PROVIDERS,
) = _install_isolated_imports()

from ddf.application.dtos import OffsetPagination, create_page
from sqlalchemy.dialects import postgresql

from src.courses.application.assessment import policies as assessment_policies
from src.courses.application.assessment.attempt_events import require_matching_submitted_attempt
from src.courses.application.assessment.attempt_rules import build_attempt
from src.courses.application.assessment.dtos.answer import FilePracticeAnswer
from src.courses.application.assessment.dtos.assignment import (
    CreateAssignmentDTO,
    CreateAssignmentRevisionDTO,
)
from src.courses.application.assessment.dtos.evaluation import (
    CreateEvaluationDTO,
    UpdateEvaluationDTO,
)
from src.courses.application.assessment.dtos.version import (
    MemberVersionResponse,
    PracticeContent,
    VersionResponse,
    VersionRules,
)
from src.courses.application.catalog import policies as catalog_policies
from src.courses.application.catalog.enums import AssignmentPolicy, NavigationPolicy
from src.courses.application.enrollment.access import course_access
from src.courses.domain.assessment.entities import (
    Assignment,
    AssignmentAttempt,
    AssignmentEvaluation,
    AssignmentVersion,
)
from src.courses.domain.assessment.enums import (
    AssignmentSource,
    AssignmentStatus,
    AssignmentType,
    AttemptStatus,
    EvaluationResult,
    EvaluationStatus,
    ExaminerType,
    UnitType,
)
from src.courses.domain.assessment.events import AttemptSubmitted
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.domain.enrollment.entities import Member
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.domain.permissions.assessment import READ_REVIEW, REVIEW
from src.courses.domain.permissions.courses import READ
from src.courses.infra.assessment.database.repos.assignment import SqlAssignmentRepository
from src.courses.infra.assessment.database.repos.attempt import SqlAssignmentAttemptRepository
from src.courses.infra.assessment.database.repos.version import SqlAssignmentVersionRepository
from src.iam.application.dtos import Identity, IdentityType
from src.iam.domain.exceptions import PermissionDeniedError
from src.shared.domain.exceptions import ForbiddenError


def _content() -> PracticeContent:
    return PracticeContent(
        type=AssignmentType.PRACTICE,
        instructions="Do this",
        tasks=["Task"],
        evaluation_criteria=[],
        submission_instructions="Submit",
    )


def _create_dto() -> CreateAssignmentDTO:
    return CreateAssignmentDTO(
        type=AssignmentType.PRACTICE,
        title="Task",
        description="",
        content=_content(),
        rules=VersionRules(required=True, max_score=10, min_score=5),
    )


def _revision_dto(title="Updated") -> CreateAssignmentRevisionDTO:
    return CreateAssignmentRevisionDTO(
        title=title,
        description="",
        content=_content(),
        rules=VersionRules(required=True, max_score=10, min_score=5),
    )


def _assignment(*, course_id, program_id, unit_id, unit_type, status=AssignmentStatus.DRAFT):
    now = datetime.now(UTC)
    return Assignment(
        id=uuid4(),
        created_at=now,
        updated_at=now,
        course_version_id=program_id,
        type=AssignmentType.PRACTICE,
        source=AssignmentSource.TEACHER,
        status=status,
        unit_type=unit_type,
        unit_id=unit_id,
    )


def _program(course_id, program_id, status=CourseVersionStatus.DRAFT, number=12):
    return type(
        "Program",
        (),
        {
            "id": program_id,
            "course_id": course_id,
            "status": status,
            "version": number,
            "assignment_settings": {},
            "is_deleted": False,
        },
    )()


def _course():
    return type("Course", (), {"id": uuid4(), "is_archived": False})()


def _submitted_handler_context(policy):
    mock_evaluate.reset_mock(side_effect=True, return_value=True)
    event_broker.publish.reset_mock(side_effect=True, return_value=True)
    course_id, program_id, member_id = uuid4(), uuid4(), uuid4()
    assignment = _assignment(
        course_id=course_id,
        program_id=program_id,
        unit_id=course_id,
        unit_type=UnitType.COURSE,
        status=AssignmentStatus.PUBLISHED,
    )
    member = Member(
        id=member_id,
        role=MemberRole.STUDENT,
        course_id=course_id,
        user_id=uuid4(),
        course_version_id=program_id,
    )
    revision_id = uuid4()
    attempt = AssignmentAttempt(
        id=uuid4(),
        assignment_id=assignment.id,
        version_id=revision_id,
        member_id=member.id,
        attempt=1,
        status=AttemptStatus.SUBMITTED,
        answers=FilePracticeAnswer(
            type=AssignmentType.PRACTICE, stored_object_id=uuid4()
        ).model_dump(mode="json"),
    )
    revision = AssignmentVersion(
        id=revision_id,
        assignment_id=assignment.id,
        version=4,
        title="Pinned original revision",
        description="",
        content=_content().model_dump(mode="json"),
        rules=VersionRules(required=True, max_score=10, min_score=0).model_dump(mode="json"),
    )
    event = AttemptSubmitted(
        attempt_id=attempt.id,
        assignment_id=assignment.id,
        version_id=revision_id,
        member_id=member.id,
    )
    attempt_repo, assignment_repo, version_repo = AsyncMock(), AsyncMock(), AsyncMock()
    evaluation_repo, member_repo, course_repo, program_repo = (AsyncMock() for _ in range(4))
    attempt_repo.read_for_lock.return_value = attempt
    assignment_repo.read.return_value = assignment
    version_repo.read_with_assignment_id.return_value = revision
    member_repo.read.return_value = member
    program_repo.read.return_value = _program(course_id, program_id, CourseVersionStatus.ARCHIVED)
    course_repo.read_assignment_settings_for_version.return_value = SimpleNamespace(
        evaluation_policy=policy
    )
    created = []

    async def find_completed(attempt_id, examiner_type):
        return [evaluation for evaluation in created if evaluation.attempt_id == attempt_id]

    async def create_evaluation(evaluation):
        created.append(evaluation)

    evaluation_repo.find_completed.side_effect = find_completed
    evaluation_repo.create.side_effect = create_evaluation
    return SimpleNamespace(
        event=event,
        attempt=attempt,
        revision=revision,
        attempt_repo=attempt_repo,
        assignment_repo=assignment_repo,
        version_repo=version_repo,
        evaluation_repo=evaluation_repo,
        member_repo=member_repo,
        course_repo=course_repo,
        program_repo=program_repo,
        created=created,
    )


async def _run_submitted_handler(context, transaction, session=None):
    return await on_attempt_submitted(
        event=context.event,
        attempt_repo=context.attempt_repo,
        version_repo=context.version_repo,
        evaluation_repo=context.evaluation_repo,
        member_repo=context.member_repo,
        course_repo=context.course_repo,
        program_repo=context.program_repo,
        transaction=transaction,
        assignment_repo=context.assignment_repo,
        session=session or AsyncMock(),
    )


@pytest.mark.parametrize(
    "policy", [AssignmentPolicy.TEACHER_ONLY, AssignmentPolicy.AI_ONLY, AssignmentPolicy.HYBRID]
)
@pytest.mark.asyncio
async def test_attempt_submitted_handler_routes_each_pinned_evaluation_policy(policy):
    context = _submitted_handler_context(policy)
    event_broker.publish.reset_mock()
    mock_evaluate.reset_mock()
    mock_evaluate.return_value = SimpleNamespace(
        result=EvaluationResult.PASSED, score=9, feedback="checked"
    )
    transaction = AsyncMock()
    on_attempt_submitted.__globals__["register_lesson_progress_update"] = AsyncMock()

    await _run_submitted_handler(context, transaction)

    context.course_repo.read_assignment_settings_for_version.assert_awaited_once_with(
        context.assignment_repo.read.return_value.course_version_id
    )
    if policy is AssignmentPolicy.TEACHER_ONLY:
        event_broker.publish.assert_awaited_once()
        mock_evaluate.assert_not_awaited()
        context.evaluation_repo.create.assert_not_awaited()
    else:
        mock_evaluate.assert_awaited_once()
        context.evaluation_repo.create.assert_awaited_once()
        transaction.assert_awaited_once()
        assert len(context.created) == 1


@pytest.mark.parametrize("policy", [AssignmentPolicy.AI_ONLY, AssignmentPolicy.HYBRID])
@pytest.mark.asyncio
async def test_attempt_submitted_handler_redelivery_creates_only_one_result(policy):
    context = _submitted_handler_context(policy)
    event_broker.publish.reset_mock()
    mock_evaluate.reset_mock()
    mock_evaluate.return_value = SimpleNamespace(
        result=EvaluationResult.PASSED, score=9, feedback="checked"
    )
    on_attempt_submitted.__globals__["register_lesson_progress_update"] = AsyncMock()

    async def commit(_evaluation):
        return None

    await _run_submitted_handler(context, commit)
    await _run_submitted_handler(context, commit)

    mock_evaluate.assert_awaited_once()
    context.evaluation_repo.create.assert_awaited_once()
    assert len(context.created) == 1


@pytest.mark.parametrize("mismatch", ["attempt_id", "assignment_id", "version_id", "member_id"])
@pytest.mark.asyncio
async def test_attempt_submitted_handler_rejects_unlinked_event_before_effects(mismatch):
    context = _submitted_handler_context(AssignmentPolicy.AI_ONLY)
    event = context.event
    context.event = replace(event, **{mismatch: uuid4()})
    event_broker.publish.reset_mock()
    mock_evaluate.reset_mock()

    with pytest.raises(InvalidStateError):
        await _run_submitted_handler(context, AsyncMock())

    context.assignment_repo.read.assert_not_awaited()
    context.version_repo.read_with_assignment_id.assert_not_awaited()
    context.member_repo.read.assert_not_awaited()
    context.course_repo.read_assignment_settings_for_version.assert_not_awaited()
    context.evaluation_repo.create.assert_not_awaited()
    event_broker.publish.assert_not_awaited()
    mock_evaluate.assert_not_awaited()


@pytest.mark.parametrize("failure", [RuntimeError("before commit"), asyncio.CancelledError()])
@pytest.mark.asyncio
async def test_attempt_submitted_handler_rolls_back_uncommitted_evaluation(failure):
    context = _submitted_handler_context(AssignmentPolicy.AI_ONLY)
    mock_evaluate.reset_mock()
    mock_evaluate.return_value = SimpleNamespace(
        result=EvaluationResult.PASSED, score=9, feedback="checked"
    )

    async def rollback(_evaluation):
        context.created.clear()
        raise failure

    session = AsyncMock()
    with pytest.raises(type(failure)):
        await _run_submitted_handler(context, rollback, session)

    session.rollback.assert_awaited_once()
    assert context.created == []
    context.evaluation_repo.create.assert_awaited_once()


@pytest.mark.asyncio
async def test_ddf_publish_failure_after_commit_does_not_roll_back_committed_write():
    unit_of_work, publisher = AsyncMock(), AsyncMock()
    publisher.side_effect = RuntimeError("broker unavailable")
    dispatcher = EventDispatcher(uow=unit_of_work, evnt_publisher=publisher)
    attempt = AssignmentAttempt(
        id=uuid4(),
        assignment_id=uuid4(),
        version_id=uuid4(),
        member_id=uuid4(),
        attempt=1,
        status=AttemptStatus.IN_PROGRESS,
    )
    attempt.submit(
        at=datetime.now(UTC),
        answers=FilePracticeAnswer(
            type=AssignmentType.PRACTICE, stored_object_id=uuid4()
        ).model_dump(mode="json"),
    )

    with pytest.raises(RuntimeError, match="broker unavailable"):
        await dispatcher(attempt)

    unit_of_work.commit.assert_awaited_once()
    unit_of_work.rollback.assert_not_awaited()
    publisher.assert_awaited_once()


@pytest.mark.asyncio
async def test_attempt_submitted_handler_does_not_write_when_evaluation_is_cancelled():
    context = _submitted_handler_context(AssignmentPolicy.AI_ONLY)
    mock_evaluate.reset_mock(side_effect=True, return_value=True)
    mock_evaluate.side_effect = asyncio.CancelledError
    session = AsyncMock()

    with pytest.raises(asyncio.CancelledError):
        await _run_submitted_handler(context, AsyncMock(), session)

    session.rollback.assert_awaited_once()
    context.evaluation_repo.create.assert_not_awaited()
    assert context.created == []


@pytest.mark.asyncio
async def test_post_commit_publish_failure_keeps_result_and_redelivery_does_not_duplicate():
    context = _submitted_handler_context(AssignmentPolicy.AI_ONLY)
    mock_evaluate.reset_mock()
    mock_evaluate.return_value = SimpleNamespace(
        result=EvaluationResult.PASSED, score=9, feedback="checked"
    )
    committed = []

    async def commit_then_publish_failure(evaluation):
        committed.append(evaluation)
        raise RuntimeError("broker publish failed after database commit")

    session = AsyncMock()
    with pytest.raises(RuntimeError, match="after database commit"):
        await _run_submitted_handler(context, commit_then_publish_failure, session)
    session.rollback.assert_awaited_once()
    await _run_submitted_handler(context, AsyncMock())

    assert len(committed) == 1
    assert len(context.created) == 1
    context.evaluation_repo.create.assert_awaited_once()
    mock_evaluate.assert_awaited_once()


@pytest.mark.parametrize("mismatch", ["assignment_version", "program_course", "member_version"])
@pytest.mark.asyncio
async def test_attempt_submitted_handler_rejects_broken_parent_chain(mismatch):
    context = _submitted_handler_context(AssignmentPolicy.AI_ONLY)
    if mismatch == "assignment_version":
        context.version_repo.read_with_assignment_id.return_value = None
    elif mismatch == "program_course":
        context.program_repo.read.return_value.course_id = uuid4()
    else:
        context.member_repo.read.return_value.course_version_id = uuid4()
    mock_evaluate.reset_mock()

    with pytest.raises(NotFoundError):
        await _run_submitted_handler(context, AsyncMock())

    context.evaluation_repo.create.assert_not_awaited()
    mock_evaluate.assert_not_awaited()


@pytest.mark.parametrize("mismatch", ["attempt_id", "assignment_id", "version_id", "member_id"])
def test_submitted_event_rejects_each_mismatched_identity(mismatch):
    attempt = AssignmentAttempt(
        id=uuid4(),
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        assignment_id=uuid4(),
        version_id=uuid4(),
        member_id=uuid4(),
        attempt=1,
        status=AttemptStatus.SUBMITTED,
    )
    event = AttemptSubmitted(
        attempt_id=attempt.id,
        assignment_id=attempt.assignment_id,
        version_id=attempt.version_id,
        member_id=attempt.member_id,
    )
    values = {
        "attempt_id": uuid4(),
        "assignment_id": uuid4(),
        "version_id": uuid4(),
        "member_id": uuid4(),
    }
    event = replace(event, **{mismatch: values[mismatch]})

    with pytest.raises(InvalidStateError):
        require_matching_submitted_attempt(event, attempt)


@pytest.mark.parametrize(
    "status", [AttemptStatus.IN_PROGRESS, AttemptStatus.CANCELLED, AttemptStatus.EXPIRED]
)
def test_submitted_event_rejects_attempt_not_submitted(status):
    attempt = AssignmentAttempt(
        id=uuid4(),
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        assignment_id=uuid4(),
        version_id=uuid4(),
        member_id=uuid4(),
        attempt=1,
        status=status,
    )
    event = AttemptSubmitted(
        attempt_id=attempt.id,
        assignment_id=attempt.assignment_id,
        version_id=attempt.version_id,
        member_id=attempt.member_id,
    )

    with pytest.raises(InvalidStateError):
        require_matching_submitted_attempt(event, attempt)


@pytest.mark.parametrize("unit_type", [UnitType.COURSE, UnitType.MODULE, UnitType.LESSON])
@pytest.mark.asyncio
async def test_submit_checks_exact_member_unit_type_and_pinned_assignment_revision(unit_type):
    course_id, program_id, unit_id, member_id = uuid4(), uuid4(), uuid4(), uuid4()
    if unit_type is UnitType.COURSE:
        unit_id = course_id
    member = Member(
        id=member_id,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        role=MemberRole.STUDENT,
        course_id=course_id,
        user_id=uuid4(),
        course_version_id=program_id,
    )
    assignment = _assignment(
        course_id=course_id,
        program_id=program_id,
        unit_id=unit_id,
        unit_type=unit_type,
        status=AssignmentStatus.PUBLISHED,
    )
    attempt = AssignmentAttempt(
        id=uuid4(),
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        assignment_id=assignment.id,
        version_id=uuid4(),
        member_id=member.id,
        attempt=1,
        status=AttemptStatus.IN_PROGRESS,
    )
    version = AssignmentVersion(
        id=attempt.version_id,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        assignment_id=assignment.id,
        version=3,
        title="Pinned revision",
        description="",
        content={},
        rules=VersionRules(required=True, max_score=10, min_score=0).model_dump(mode="json"),
    )
    ownership_repo, member_repo = AsyncMock(), AsyncMock()
    ownership_repo.read_course_ownership.return_value = (
        course_id,
        uuid4() if unit_type is UnitType.LESSON else None,
        None if unit_type is UnitType.COURSE else program_id,
    )
    member_repo.read_active_student_for_course.return_value = member
    attempt_repo, assignment_repo, version_repo, dispatcher = (
        AsyncMock(),
        AsyncMock(),
        AsyncMock(),
        AsyncMock(),
    )
    attempt_repo.read_for_lock.return_value = attempt
    assignment_repo.read.return_value = assignment
    version_repo.read_with_assignment_id.return_value = version
    answers = FilePracticeAnswer(type=AssignmentType.PRACTICE, stored_object_id=uuid4())

    await send_for_check(
        unit_id=unit_id,
        unit_type=unit_type,
        user_id=member.user_id,
        member_repo=member_repo,
        unit_repo=ownership_repo,
        answers=answers,
        attempt_id=attempt.id,
        attempt_repo=attempt_repo,
        version_repo=version_repo,
        transaction=dispatcher,
        assignment_repo=assignment_repo,
        session=AsyncMock(),
    )

    member_repo.read_active_student_for_course.assert_awaited_once_with(
        user_id=member.user_id,
        course_id=course_id,
    )
    assert attempt.status is AttemptStatus.SUBMITTED
    assert attempt.version_id == version.id
    attempt_repo.update.assert_awaited_once_with(attempt)
    dispatcher.assert_awaited_once_with(attempt)


@pytest.mark.parametrize("unit_type", [UnitType.COURSE, UnitType.MODULE, UnitType.LESSON])
@pytest.mark.asyncio
async def test_create_binds_assignment_to_explicit_program_and_unit(unit_type):
    course_id, program_id, unit_id = uuid4(), uuid4(), uuid4()
    if unit_type is UnitType.COURSE:
        unit_id = course_id
    course_repo, program_repo, unit_repo = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = _course()
    program_repo.lock_for_update.return_value = _program(course_id, program_id, number=27)
    unit_repo.read_course_ownership.return_value = (course_id, uuid4(), program_id)
    assignments, versions, session = AsyncMock(), AsyncMock(), AsyncMock()

    result = await create(
        course_id,
        program_id,
        unit_id,
        unit_type,
        _create_dto(),
        course_repo,
        program_repo,
        unit_repo,
        versions,
        assignments,
        session,
    )

    created = assignments.create.await_args.args[0]
    first_version = versions.create.await_args.args[0]
    assert created.course_version_id == program_id
    assert created.unit_type is unit_type and created.unit_id == unit_id
    assert first_version.version == 1 != 27
    assert result.assignment.id == created.id
    session.commit.assert_awaited_once()


@pytest.mark.parametrize("unit_type", [UnitType.COURSE, UnitType.MODULE, UnitType.LESSON])
@pytest.mark.parametrize(
    "ownership", ["other_program_same_course", "other_course", "missing_unit"]
)
@pytest.mark.asyncio
async def test_create_rejects_unit_not_belonging_to_target_program(unit_type, ownership):
    course_id, program_id, unit_id = uuid4(), uuid4(), uuid4()
    if unit_type is UnitType.COURSE:
        unit_id = uuid4()
    course_repo, program_repo, unit_repo = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = _course()
    program_repo.lock_for_update.return_value = _program(course_id, program_id)
    unit_repo.read_course_ownership.return_value = {
        "other_program_same_course": (course_id, uuid4(), uuid4()),
        "other_course": (uuid4(), uuid4(), program_id),
        "missing_unit": None,
    }[ownership]
    assignments, versions, session = AsyncMock(), AsyncMock(), AsyncMock()

    with pytest.raises(NotFoundError):
        await create(
            course_id,
            program_id,
            unit_id,
            unit_type,
            _create_dto(),
            course_repo,
            program_repo,
            unit_repo,
            versions,
            assignments,
            session,
        )
    assignments.create.assert_not_awaited()
    versions.create.assert_not_awaited()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.parametrize("state", [CourseVersionStatus.PUBLISHED, CourseVersionStatus.ARCHIVED])
@pytest.mark.asyncio
async def test_create_rejects_non_draft_without_write(state):
    course_id, program_id = uuid4(), uuid4()
    course_repo, program_repo = AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = _course()
    program_repo.lock_for_update.return_value = _program(course_id, program_id, state)
    assignment_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    with pytest.raises(InvalidStateError):
        await create(
            course_id,
            program_id,
            course_id,
            UnitType.COURSE,
            _create_dto(),
            course_repo,
            program_repo,
            AsyncMock(),
            version_repo,
            assignment_repo,
            session,
        )
    assignment_repo.create.assert_not_awaited()
    version_repo.create.assert_not_awaited()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.parametrize("unit_type", [UnitType.COURSE, UnitType.MODULE, UnitType.LESSON])
@pytest.mark.asyncio
async def test_create_revision_numbers_are_assignment_local_and_append_only(unit_type):
    course_id, program_id, unit_id = uuid4(), uuid4(), uuid4()
    if unit_type is UnitType.COURSE:
        unit_id = course_id
    old = _assignment(
        course_id=course_id, program_id=program_id, unit_id=unit_id, unit_type=unit_type
    )
    original_version = AssignmentVersion(
        id=uuid4(),
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        assignment_id=old.id,
        version=4,
        title="Original",
        description="",
        content=_content().model_dump(mode="json"),
        rules=VersionRules(required=True, max_score=10, min_score=5).model_dump(mode="json"),
    )
    course_repo, program_repo, assignment_repo, version_repo = (
        AsyncMock(),
        AsyncMock(),
        AsyncMock(),
        AsyncMock(),
    )
    program = _program(course_id, program_id, number=29)
    assignment_repo.read.return_value = old
    assignment_repo.lock_for_update.return_value = old
    program_repo.read.return_value = program
    program_repo.lock_for_update.return_value = program
    course_repo.lock_for_update.return_value = _course()
    version_repo.next_number.return_value = 5
    session = AsyncMock()

    module_repo, lesson_repo = AsyncMock(), AsyncMock()
    module_repo.read_course_ownership.return_value = (course_id, uuid4(), program_id)
    lesson_repo.read_course_ownership.return_value = (course_id, uuid4(), program_id)
    await create_revision(
        old.id,
        _revision_dto(),
        assignment_repo,
        version_repo,
        program_repo,
        course_repo,
        module_repo,
        lesson_repo,
        session,
    )

    appended = version_repo.create.await_args.args[0]
    assert appended.version == 5 and appended.version != program.version
    assert original_version.version == 4 and original_version.title == "Original"
    assert appended.id != original_version.id
    assignment_repo.update.assert_not_awaited()
    session.commit.assert_awaited_once()


@pytest.mark.parametrize("unit_type", [UnitType.COURSE, UnitType.MODULE, UnitType.LESSON])
@pytest.mark.asyncio
async def test_change_status_checks_exact_program_unit_and_commits(unit_type):
    course_id, program_id, unit_id = uuid4(), uuid4(), uuid4()
    if unit_type is UnitType.COURSE:
        unit_id = course_id
    assignment = _assignment(
        course_id=course_id, program_id=program_id, unit_id=unit_id, unit_type=unit_type
    )
    repo, course_repo, program_repo, unit_repo, session = (AsyncMock() for _ in range(5))
    repo.read.return_value = assignment
    repo.lock_for_update.return_value = assignment
    program_repo.read.return_value = _program(course_id, program_id)
    program_repo.lock_for_update.return_value = _program(course_id, program_id)
    course_repo.lock_for_update.return_value = type(
        "Course", (), {"id": course_id, "is_archived": False}
    )()
    unit_repo.read_course_ownership.return_value = (course_id, uuid4(), program_id)

    updated = await change_status(
        unit_id,
        unit_type,
        assignment.id,
        AssignmentStatus.PUBLISHED,
        repo,
        course_repo,
        program_repo,
        unit_repo,
        session,
    )
    assert updated.status is AssignmentStatus.PUBLISHED
    repo.update.assert_awaited_once_with(assignment)
    session.commit.assert_awaited_once()


@pytest.mark.parametrize(
    "state",
    [
        CourseVersionStatus.PUBLISHED,
        CourseVersionStatus.ARCHIVED,
        CourseVersionStatus.IN_GENERATION,
    ],
)
@pytest.mark.asyncio
async def test_change_status_rejects_non_draft_without_write(state):
    course_id, program_id = uuid4(), uuid4()
    assignment = _assignment(
        course_id=course_id, program_id=program_id, unit_id=course_id, unit_type=UnitType.COURSE
    )
    repo, course_repo, program_repo, unit_repo, session = (AsyncMock() for _ in range(5))
    repo.read.return_value = assignment
    program_repo.read.return_value = _program(course_id, program_id)
    program_repo.lock_for_update.return_value = _program(course_id, program_id, state)
    course_repo.lock_for_update.return_value = type(
        "Course", (), {"id": course_id, "is_archived": False}
    )()
    with pytest.raises(InvalidStateError):
        await change_status(
            course_id,
            UnitType.COURSE,
            assignment.id,
            AssignmentStatus.PUBLISHED,
            repo,
            course_repo,
            program_repo,
            unit_repo,
            session,
        )
    repo.update.assert_not_awaited()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.parametrize("unit_type", [UnitType.COURSE, UnitType.MODULE, UnitType.LESSON])
@pytest.mark.asyncio
async def test_change_status_rejects_unrelated_assignment_or_unit_without_write(unit_type):
    course_id, program_id, unit_id = uuid4(), uuid4(), uuid4()
    if unit_type is UnitType.COURSE:
        unit_id = course_id
    assignment = _assignment(
        course_id=course_id, program_id=program_id, unit_id=unit_id, unit_type=unit_type
    )
    repo, course_repo, program_repo, unit_repo, session = (AsyncMock() for _ in range(5))
    repo.read.return_value = assignment
    repo.lock_for_update.return_value = assignment
    program_repo.read.return_value = _program(course_id, program_id)
    program_repo.lock_for_update.return_value = _program(course_id, program_id)
    course_repo.lock_for_update.return_value = type(
        "Course", (), {"id": course_id, "is_archived": False}
    )()
    with pytest.raises(NotFoundError):
        await change_status(
            uuid4(),
            unit_type,
            assignment.id,
            AssignmentStatus.PUBLISHED,
            repo,
            course_repo,
            program_repo,
            unit_repo,
            session,
        )
    repo.update.assert_not_awaited()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.parametrize("reader", ["student", "teacher"])
@pytest.mark.asyncio
async def test_direct_version_access_rejects_unrelated_assignment_and_revision(reader):
    assignment_id, unrelated_id, program_id, version_id = uuid4(), uuid4(), uuid4(), uuid4()
    assignment = _assignment(
        course_id=uuid4(),
        program_id=program_id,
        unit_id=uuid4(),
        unit_type=UnitType.COURSE,
        status=AssignmentStatus.PUBLISHED,
    )
    assignment.id = assignment_id
    version_repo, assignment_repo, program_repo, member_repo, course_repo = (
        AsyncMock() for _ in range(5)
    )
    assignment_repo.read.return_value = assignment
    version_repo.read_with_assignment_id.return_value = None
    program_repo.read.return_value = _program(uuid4(), program_id, CourseVersionStatus.PUBLISHED)
    identity = Identity(
        id=uuid4(),
        type=IdentityType.USER,
        organization_id=uuid4(),
        permissions=frozenset({READ_REVIEW.code}),
    )

    with pytest.raises(NotFoundError):
        if reader == "student":
            await read_student_version(
                assignment_id,
                version_id,
                identity,
                assignment_repo,
                version_repo,
                program_repo,
                member_repo,
                course_repo,
                AsyncMock(),
                AsyncMock(),
                AsyncMock(),
            )
        else:
            await read_teacher_version(
                assignment_id,
                unrelated_id,
                identity,
                assignment_repo,
                version_repo,
                program_repo,
                course_repo,
                member_repo,
            )
    version_repo.read_with_assignment_id.assert_awaited_once_with(
        assignment_id, version_id if reader == "student" else unrelated_id
    )
    course_repo.read_course_ownership.assert_not_awaited()
    member_repo.read_active_student_for_course.assert_not_awaited()


@pytest.mark.parametrize("unit_type", [UnitType.COURSE, UnitType.MODULE, UnitType.LESSON])
@pytest.mark.asyncio
async def test_student_version_access_returns_latest_version_for_exact_pinned_program(unit_type):
    assignment_id, program_id, version_id, course_id = uuid4(), uuid4(), uuid4(), uuid4()
    unit_id = course_id if unit_type is UnitType.COURSE else uuid4()
    assignment = _assignment(
        course_id=course_id,
        program_id=program_id,
        unit_id=unit_id,
        unit_type=unit_type,
        status=AssignmentStatus.PUBLISHED,
    )
    assignment.id = assignment_id
    revision = AssignmentVersion(
        id=version_id,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        assignment_id=assignment_id,
        version=3,
        title="Current",
        description="",
        content=_content().model_dump(mode="json"),
        rules=VersionRules(required=True, max_score=10, min_score=5).model_dump(mode="json"),
    )
    (
        assignment_repo,
        version_repo,
        program_repo,
        member_repo,
        course_repo,
        module_repo,
        lesson_repo,
    ) = (AsyncMock() for _ in range(7))
    assignment_repo.read.return_value = assignment
    version_repo.read_with_assignment_id.return_value = revision
    version_repo.read_latest_version.return_value = revision
    program_repo.read.return_value = _program(course_id, program_id, CourseVersionStatus.ARCHIVED)
    member_repo.read_active_student_for_course.return_value = type(
        "Member", (), {"role": MemberRole.STUDENT, "course_version_id": program_id}
    )()
    identity = Identity(
        id=uuid4(), type=IdentityType.USER, organization_id=uuid4(), permissions=frozenset()
    )
    course_repo.read_course_organization_id.return_value = identity.organization_id
    course_repo.read_course_settings_for_version.return_value = SimpleNamespace(
        navigation_policy=NavigationPolicy.FREE
    )
    course_repo.read_course_ownership.return_value = (course_id, uuid4(), uuid4())
    module_repo.read_course_ownership.return_value = (course_id, uuid4(), program_id)
    lesson_repo.read_course_ownership.return_value = (course_id, uuid4(), program_id)

    result = await read_student_version(
        assignment_id,
        version_id,
        identity,
        assignment_repo,
        version_repo,
        program_repo,
        member_repo,
        course_repo,
        module_repo,
        lesson_repo,
        AsyncMock(),
    )
    assert result.id == version_id and result.version == 3
    version_repo.read_with_assignment_id.assert_awaited_once_with(assignment_id, version_id)
    version_repo.read_latest_version.assert_awaited_once_with(assignment_id)
    if unit_type is UnitType.MODULE:
        module_repo.read_course_ownership.assert_awaited_once_with(unit_id)
    elif unit_type is UnitType.LESSON:
        lesson_repo.read_course_ownership.assert_awaited_once_with(unit_id)


@pytest.mark.parametrize("unit_type", [UnitType.COURSE, UnitType.MODULE, UnitType.LESSON])
@pytest.mark.parametrize("failure", ["organization", "disabled_type", "unrelated_unit"])
@pytest.mark.asyncio
async def test_student_version_access_rejects_unavailable_scope(unit_type, failure):
    course_id, program_id, assignment_id, version_id = (uuid4() for _ in range(4))
    unit_id = course_id if unit_type is UnitType.COURSE else uuid4()
    if failure == "unrelated_unit" and unit_type is UnitType.COURSE:
        unit_id = uuid4()
    assignment = _assignment(
        course_id=course_id,
        program_id=program_id,
        unit_id=unit_id,
        unit_type=unit_type,
        status=AssignmentStatus.PUBLISHED,
    )
    assignment.id = assignment_id
    revision = AssignmentVersion(
        id=version_id,
        assignment_id=assignment_id,
        version=1,
        title="Task",
        description="",
        content=_content().model_dump(mode="json"),
        rules=VersionRules(required=True, max_score=10, min_score=5).model_dump(mode="json"),
    )
    (
        assignment_repo,
        version_repo,
        program_repo,
        member_repo,
        course_repo,
        module_repo,
        lesson_repo,
    ) = (AsyncMock() for _ in range(7))
    assignment_repo.read.return_value = assignment
    version_repo.read_with_assignment_id.return_value = revision
    version_repo.read_latest_version.return_value = revision
    program = _program(course_id, program_id, CourseVersionStatus.ARCHIVED)
    if failure == "disabled_type":
        program.assignment_settings = {"practiceEnabled": False}
    program_repo.read.return_value = program
    member_repo.read_active_student_for_course.return_value = type(
        "Member", (), {"role": MemberRole.STUDENT, "course_version_id": program_id}
    )()
    identity = Identity(
        id=uuid4(),
        type=IdentityType.USER,
        organization_id=uuid4(),
        permissions=frozenset(),
    )
    course_repo.read_course_organization_id.return_value = (
        uuid4() if failure == "organization" else identity.organization_id
    )
    course_repo.read_course_ownership.return_value = (course_id, uuid4(), uuid4())
    module_repo.read_course_ownership.return_value = (
        course_id,
        uuid4(),
        uuid4() if failure == "unrelated_unit" else program_id,
    )
    lesson_repo.read_course_ownership.return_value = (
        course_id,
        uuid4(),
        uuid4() if failure == "unrelated_unit" else program_id,
    )

    expected = (
        InvalidStateError
        if failure == "disabled_type"
        else ForbiddenError
        if failure == "organization"
        else NotFoundError
    )
    with pytest.raises(expected):
        await read_student_version(
            assignment_id,
            version_id,
            identity,
            assignment_repo,
            version_repo,
            program_repo,
            member_repo,
            course_repo,
            module_repo,
            lesson_repo,
            AsyncMock(),
        )


@pytest.mark.asyncio
async def test_direct_lesson_assignment_version_respects_sequential_navigation():
    course_id, program_id, lesson_id, assignment_id, revision_id = (uuid4() for _ in range(5))
    assignment = _assignment(
        course_id=course_id,
        program_id=program_id,
        unit_id=lesson_id,
        unit_type=UnitType.LESSON,
        status=AssignmentStatus.PUBLISHED,
    )
    assignment.id = assignment_id
    revision = AssignmentVersion(
        id=revision_id,
        assignment_id=assignment_id,
        version=1,
        title="Task",
        description="",
        content=_content().model_dump(mode="json"),
        rules=VersionRules(required=True, max_score=10, min_score=5).model_dump(mode="json"),
    )
    (
        assignment_repo,
        version_repo,
        program_repo,
        member_repo,
        course_repo,
        module_repo,
        lesson_repo,
        progress_repo,
    ) = (AsyncMock() for _ in range(8))
    assignment_repo.read.return_value = assignment
    version_repo.read_with_assignment_id.return_value = revision
    version_repo.read_latest_version.return_value = revision
    program_repo.read.return_value = _program(course_id, program_id, CourseVersionStatus.PUBLISHED)
    member_repo.read_active_student_for_course.return_value = SimpleNamespace(
        id=uuid4(), role=MemberRole.STUDENT, course_version_id=program_id
    )
    identity = Identity(
        id=uuid4(),
        type=IdentityType.USER,
        organization_id=uuid4(),
        permissions=frozenset(),
    )
    course_repo.read_course_organization_id.return_value = identity.organization_id
    course_repo.read_course_settings_for_version.return_value = SimpleNamespace(
        navigation_policy=NavigationPolicy.SEQUENTIAL
    )
    lesson_repo.read_course_ownership.return_value = (course_id, uuid4(), program_id)
    lesson_repo.read_previous_lesson_id.return_value = uuid4()
    progress_repo.get_by_member.return_value = None

    with pytest.raises(ForbiddenError, match="previous lesson"):
        await read_student_version(
            assignment_id,
            revision_id,
            identity,
            assignment_repo,
            version_repo,
            program_repo,
            member_repo,
            course_repo,
            module_repo,
            lesson_repo,
            progress_repo,
        )
    lesson_repo.read_previous_lesson_id.assert_awaited_once_with(program_id, lesson_id)
    version_repo.read_latest_version.assert_not_awaited()


@pytest.mark.parametrize("reader", ["student", "teacher"])
@pytest.mark.asyncio
async def test_direct_version_access_rejects_soft_deleted_assignment(reader):
    assignment_repo = AsyncMock()
    assignment_repo.read.return_value = None
    version_repo, program_repo, member_repo, course_repo = (AsyncMock() for _ in range(4))
    identity = Identity(
        id=uuid4(), type=IdentityType.USER, organization_id=uuid4(), permissions=frozenset()
    )
    assignment_id, version_id = uuid4(), uuid4()
    with pytest.raises(NotFoundError):
        if reader == "student":
            await read_student_version(
                assignment_id,
                version_id,
                identity,
                assignment_repo,
                version_repo,
                program_repo,
                member_repo,
                course_repo,
                AsyncMock(),
                AsyncMock(),
                AsyncMock(),
            )
        else:
            await read_teacher_version(
                assignment_id,
                version_id,
                identity,
                assignment_repo,
                version_repo,
                program_repo,
                course_repo,
                member_repo,
            )
    version_repo.read_with_assignment_id.assert_not_awaited()
    program_repo.read.assert_not_awaited()


def _identity(org_id, permission):
    return Identity(
        id=uuid4(),
        type=IdentityType.USER,
        organization_id=org_id,
        permissions=frozenset({permission.code}),
    )


@pytest.mark.parametrize(
    "permission_ok,organization_ok", [(True, True), (False, True), (True, False)]
)
@pytest.mark.asyncio
async def test_teacher_version_access_enforces_read_review_permission_and_org(
    permission_ok, organization_ok
):
    assignment_id, version_id, program_id, course_id, org_id = (
        uuid4(),
        uuid4(),
        uuid4(),
        uuid4(),
        uuid4(),
    )
    assignment = _assignment(
        course_id=course_id,
        program_id=program_id,
        unit_id=course_id,
        unit_type=UnitType.COURSE,
        status=AssignmentStatus.PUBLISHED,
    )
    assignment.id = assignment_id
    revision = AssignmentVersion(
        id=version_id,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        assignment_id=assignment_id,
        version=8,
        title="Revision",
        description="",
        content=_content().model_dump(mode="json"),
        rules=VersionRules(required=True, max_score=10, min_score=5).model_dump(mode="json"),
    )
    assignment_repo, version_repo, program_repo, course_repo, member_repo = (
        AsyncMock() for _ in range(5)
    )
    assignment_repo.read.return_value = assignment
    version_repo.read_with_assignment_id.return_value = revision
    program_repo.read.return_value = _program(course_id, program_id, CourseVersionStatus.PUBLISHED)
    course_repo.read_course_ownership.return_value = (course_id, uuid4(), program_id)
    course_repo.read_course_organization_id.return_value = org_id if organization_ok else uuid4()
    member_repo.read_role.return_value = MemberRole.TEACHER
    identity = (
        _identity(org_id, READ_REVIEW)
        if permission_ok
        else _identity(org_id, _MissingPermission("missing.read.review"))
    )

    if permission_ok and organization_ok:
        response = await read_teacher_version(
            assignment_id,
            version_id,
            identity,
            assignment_repo,
            version_repo,
            program_repo,
            course_repo,
            member_repo,
        )
        assert response.version == 8
    else:
        with pytest.raises(PermissionDeniedError):
            await read_teacher_version(
                assignment_id,
                version_id,
                identity,
                assignment_repo,
                version_repo,
                program_repo,
                course_repo,
                member_repo,
            )


class _MissingPermission:
    def __init__(self, permission_code):
        self.code = permission_code


@pytest.mark.parametrize("permission", [READ_REVIEW, REVIEW])
@pytest.mark.parametrize(
    "permission_ok,organization_ok", [(True, True), (False, True), (True, False)]
)
@pytest.mark.asyncio
async def test_review_permissions_require_permission_and_same_organization(
    permission, permission_ok, organization_ok
):
    course_id, program_id, identity_org = uuid4(), uuid4(), uuid4()
    repo, member_repo = AsyncMock(), AsyncMock()
    repo.read_course_ownership.return_value = (course_id, uuid4(), program_id)
    repo.read_course_organization_id.return_value = identity_org if organization_ok else uuid4()
    member_repo.read_role.return_value = MemberRole.TEACHER
    identity = (
        _identity(identity_org, permission)
        if permission_ok
        else _identity(identity_org, _MissingPermission("missing.permission"))
    )
    if permission_ok and organization_ok:
        await course_access(repo, member_repo, identity, permission, course_id)
    else:
        with pytest.raises(PermissionDeniedError):
            await course_access(repo, member_repo, identity, permission, course_id)


@pytest.mark.parametrize(
    "state",
    [
        CourseVersionStatus.PUBLISHED,
        CourseVersionStatus.ARCHIVED,
        CourseVersionStatus.IN_GENERATION,
    ],
)
@pytest.mark.asyncio
async def test_revision_requires_draft_and_rolls_back_without_write(state):
    course_id, program_id = uuid4(), uuid4()
    assignment = _assignment(
        course_id=course_id, program_id=program_id, unit_id=course_id, unit_type=UnitType.COURSE
    )
    assignment_repo, version_repo, program_repo, course_repo, session = (
        AsyncMock() for _ in range(5)
    )
    assignment_repo.read.return_value = assignment
    program_repo.read.return_value = _program(course_id, program_id)
    course_repo.lock_for_update.return_value = _course()
    program_repo.lock_for_update.return_value = _program(course_id, program_id, state)
    with pytest.raises(InvalidStateError):
        await create_revision(
            assignment.id,
            _revision_dto(),
            assignment_repo,
            version_repo,
            program_repo,
            course_repo,
            AsyncMock(),
            AsyncMock(),
            session,
        )
    version_repo.create.assert_not_awaited()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_sql_attempt_read_filters_soft_deleted_rows():
    session = AsyncMock()
    repository = SqlAssignmentAttemptRepository(session)
    session.scalar.return_value = None

    assert await repository.read(uuid4()) is None
    statement = session.scalar.await_args.args[0]
    assert "assignment_attempts.deleted_at IS NULL" in str(statement)


@pytest.mark.asyncio
async def test_sql_assignment_read_filters_soft_deleted_rows():
    session = AsyncMock()
    repository = SqlAssignmentRepository(session)
    session.scalar.return_value = None
    assignment_id = uuid4()

    assert await repository.read(assignment_id) is None
    statement = session.scalar.await_args.args[0]
    sql = str(statement)
    assert "assignments.deleted_at IS NULL" in sql
    assert "assignments.id =" in sql


def test_real_start_attempt_http_starts_resumes_and_enforces_pinned_version_rules():
    app = FastAPI()
    setup_exception_handlers(app)
    app.include_router(attempt_router, prefix="/api/v1")
    course_id, version_id, module_id, user_id, organization_id = (uuid4() for _ in range(5))
    identity = Identity(
        id=user_id,
        type=IdentityType.USER,
        organization_id=organization_id,
        permissions=frozenset({READ.code}),
        roles=frozenset(),
    )
    identity_holder = {"value": identity}
    member = Member(
        user_id=user_id,
        course_id=course_id,
        role=MemberRole.STUDENT,
        course_version_id=version_id,
    )
    course_repo, module_repo, lesson_repo, member_repo = (AsyncMock() for _ in range(4))
    unit_repo, program_repo, assignment_repo, attempt_repo = (AsyncMock() for _ in range(4))
    version_repo, lesson_progress_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.read_course_ownership.return_value = (course_id, uuid4(), uuid4())
    course_repo.read_course_organization_id.return_value = organization_id
    unit_repo.read_course_ownership.return_value = (course_id, uuid4(), uuid4())
    unit_repo.read_course_organization_id.return_value = organization_id
    member_repo.read_role.return_value = MemberRole.STUDENT
    member_repo.read_active_student_for_course.return_value = member
    program = _program(course_id, version_id, CourseVersionStatus.ARCHIVED)
    program.assignment_settings = {"practiceEnabled": True, "testsEnabled": True}
    program_repo.read.return_value = program
    assignment_repo.list_ids_for_unit.return_value = [uuid4()]
    attempt_repo.lock_student.return_value = True
    attempt_repo.read_in_progress_attempt.return_value = None
    attempt_repo.read_last_for_version.return_value = None
    rules = VersionRules(
        required=True,
        max_score=10,
        min_score=5,
        max_attempts=1,
        time_limit_seconds=120,
    )
    revision = AssignmentVersion(
        assignment_id=assignment_repo.list_ids_for_unit.return_value[0],
        version=7,
        title="Pinned v1 task",
        description="",
        content=_content().model_dump(mode="json"),
        rules=rules.model_dump(mode="json", by_alias=True),
    )
    version_repo.read_latest_version.return_value = revision
    version_repo.read_with_assignment_id.return_value = revision
    providers = {
        _course_provider: course_repo,
        _module_provider: module_repo,
        _lesson_provider: lesson_repo,
        _member_provider: member_repo,
        _unit_provider: unit_repo,
        _program_provider: program_repo,
        _assignment_provider: assignment_repo,
        _attempt_provider: attempt_repo,
        _version_provider: version_repo,
        _lesson_progress_provider: lesson_progress_repo,
        _session_provider: session,
    }
    for provider, value in providers.items():
        app.dependency_overrides[provider] = lambda value=value: value
    app.dependency_overrides[get_current_identity] = lambda: identity_holder["value"]

    async def invoke_real_start():
        context = await require_attempt_context(
            uid=course_id,
            unit_type=UnitType.COURSE,
            identity=identity_holder["value"],
            unit_repo=unit_repo,
            member_repo=member_repo,
            lesson_repo=lesson_repo,
            course_repo=course_repo,
            lesson_progress_repo=lesson_progress_repo,
        )
        return await start_attempt(
            context,
            AssignmentType.PRACTICE,
            attempt_repo,
            assignment_repo,
            version_repo,
            program_repo,
            session,
        )

    app.dependency_overrides[start_attempt] = invoke_real_start
    url = f"/api/v1/attempts/unit/{course_id}/unit-type/course/assignment-type/practice"
    with TestClient(app) as client:
        started = client.post(url)
        assert started.status_code == 200, started.text
        started_body = started.json()
        assert started_body["version"]["assignmentId"] == str(revision.assignment_id)
        assert started_body["version"]["version"] == 7
        assert started_body["version"]["rules"]["maxAttempts"] == 1
        assert not {"required", "maxScore", "minScore"} & set(started_body["version"]["rules"])
        assert attempt_repo.create.await_args is not None, attempt_repo.mock_calls
        new_attempt = attempt_repo.create.await_args.args[0]

        attempt_repo.read_in_progress_attempt.return_value = new_attempt
        resumed = client.post(url)
        assert resumed.status_code == 200, resumed.text
        assert resumed.json()["attemptId"] == started_body["attemptId"]
        assert resumed.json()["version"]["version"] == 7
        attempt_repo.create.assert_awaited_once()

        attempt_repo.read_in_progress_attempt.return_value = None
        attempt_repo.read_last_for_version.return_value = new_attempt
        limited = client.post(url)
        assert limited.status_code == 409, limited.text
        attempt_repo.create.assert_awaited_once()

        identity_holder["value"] = _identity(uuid4(), READ)
        foreign_org = client.post(url)
        assert foreign_org.status_code == 403, foreign_org.text
        attempt_repo.create.assert_awaited_once()


def test_student_attempt_history_answers_and_evaluations_http_are_version_scoped(monkeypatch):
    app = FastAPI()
    setup_exception_handlers(app)
    app.include_router(attempt_router, prefix="/api/v1")
    app.include_router(evaluation_router, prefix="/api/v1")
    course_id, program_v1, program_v2, user_id, org_id = (uuid4() for _ in range(5))
    identity = Identity(
        id=user_id,
        type=IdentityType.USER,
        organization_id=org_id,
        permissions=frozenset({READ.code}),
        roles=frozenset(),
    )
    member = Member(
        id=uuid4(),
        user_id=user_id,
        course_id=course_id,
        role=MemberRole.STUDENT,
        course_version_id=program_v1,
    )
    assignment = _assignment(
        course_id=course_id,
        program_id=program_v1,
        unit_id=course_id,
        unit_type=UnitType.COURSE,
        status=AssignmentStatus.PUBLISHED,
    )
    attempt = AssignmentAttempt(
        id=uuid4(),
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        assignment_id=assignment.id,
        version_id=uuid4(),
        member_id=member.id,
        attempt=2,
        status=AttemptStatus.SUBMITTED,
        answers={"type": "practice", "storedObjectId": str(uuid4())},
    )
    open_attempt = AssignmentAttempt(
        id=uuid4(),
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        assignment_id=assignment.id,
        version_id=attempt.version_id,
        member_id=member.id,
        attempt=3,
        status=AttemptStatus.IN_PROGRESS,
    )
    evaluation = AssignmentEvaluation(
        id=uuid4(),
        attempt_id=attempt.id,
        examiner_type=ExaminerType.AI,
        examiner_id=None,
        status=EvaluationStatus.COMPLETED,
        result=EvaluationResult.PASSED,
        score=9,
        feedback="passed",
        completed_at=datetime.now(UTC),
    )
    course_repo, member_repo, attempt_repo = AsyncMock(), AsyncMock(), AsyncMock()
    unit_repo, assignment_repo, program_repo, version_repo, evaluation_repo, session = (
        AsyncMock() for _ in range(6)
    )
    course_repo.read_course_ownership.return_value = (course_id, user_id, program_v2)
    course_repo.read_course_organization_id.return_value = org_id
    member_repo.read.return_value = member
    unit_repo.read_course_ownership.return_value = (course_id, user_id, program_v2)
    unit_repo.read_course_organization_id.return_value = org_id
    member_repo.read_active_student_for_course.return_value = member
    member_repo.read_role.return_value = MemberRole.STUDENT
    attempt_repo.read.return_value = attempt
    attempt_repo.read_for_lock.return_value = open_attempt
    attempt_repo.read_member_unit_attempts.return_value = create_page(
        OffsetPagination(page=1, size=10),
        [
            SimpleNamespace(
                id=attempt.id,
                assignment_id=assignment.id,
                version_id=attempt.version_id,
                member_id=member.id,
                title="Pinned v1 title",
                attempt=attempt.attempt,
                status=attempt.status,
                created_at=attempt.created_at,
            )
        ],
        total=1,
    )
    assignment_repo.read.return_value = assignment
    program_repo.read.return_value = _program(course_id, program_v1, CourseVersionStatus.ARCHIVED)
    revision = AssignmentVersion(
        id=attempt.version_id,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        assignment_id=assignment.id,
        version=3,
        title="Pinned v1 revision",
        description="",
        content=_content().model_dump(mode="json"),
        rules=VersionRules(required=True, max_score=10, min_score=0).model_dump(mode="json"),
    )
    version_repo.read_with_assignment_id.return_value = revision
    evaluation_repo.read_attempt_evaluations.return_value = create_page(
        OffsetPagination(page=1, size=10), [evaluation], total=1
    )
    providers = {
        _course_provider: course_repo,
        _member_provider: member_repo,
        _attempt_provider: attempt_repo,
        _unit_provider: unit_repo,
        _assignment_provider: assignment_repo,
        _program_provider: program_repo,
        _version_provider: version_repo,
        _evaluation_provider: evaluation_repo,
        _session_provider: session,
    }
    for provider, value in providers.items():
        app.dependency_overrides[provider] = lambda value=value: value
    app.dependency_overrides[get_current_identity] = lambda: identity

    async def own_attempt_dependency():
        attempt_response = await read_attempt(
            attempt_id=attempt.id,
            uid=course_id,
            repo=attempt_repo,
            assignment_repo=assignment_repo,
            program_repo=program_repo,
            version_repo=version_repo,
            member_repo=member_repo,
            course_repo=course_repo,
            module_repo=unit_repo,
            lesson_repo=unit_repo,
        )
        return await read_my_attempt(
            uid=course_id,
            attempt=attempt_response,
            identity=identity,
            member_repo=member_repo,
            assignment_repo=assignment_repo,
            program_repo=program_repo,
        )

    async def history_dependency():
        return await read_my_unit_attempts(
            uid=course_id,
            unit_type=UnitType.COURSE,
            assignment_type=AssignmentType.PRACTICE,
            identity=identity,
            unit_repo=unit_repo,
            member_repo=member_repo,
            attempt_repo=attempt_repo,
            pagination=OffsetPagination(page=1, size=10),
        )

    async def evaluations_dependency():
        own_attempt = await own_attempt_dependency()

        return await read_my_attempt_evaluations(
            attempt=own_attempt,
            evaluation_repo=evaluation_repo,
            pagination=OffsetPagination(page=1, size=10),
        )

    app.dependency_overrides[read_my_attempt] = own_attempt_dependency
    app.dependency_overrides[read_my_unit_attempts] = history_dependency
    app.dependency_overrides[read_my_attempt_evaluations] = evaluations_dependency
    submit_route = next(
        route for route in attempt_router.routes if getattr(route, "path", "").endswith("/submit")
    )

    async def isolated_submit_helper(**kwargs):
        kwargs.update(
            member_repo=member_repo,
            unit_repo=unit_repo,
            attempt_repo=attempt_repo,
            assignment_repo=assignment_repo,
            version_repo=version_repo,
            transaction=session,
            session=session,
        )
        return await send_for_check(**kwargs)

    submit_spy = AsyncMock(side_effect=isolated_submit_helper)
    monkeypatch.setitem(submit_route.endpoint.__globals__, "send_for_check", submit_spy)

    with TestClient(app) as client:
        own_answers = client.get(f"/api/v1/attempts/{attempt.id}/my/courses/{course_id}")
        history = client.get(
            f"/api/v1/attempts/my/unit/{course_id}/unit-type/course/type/practice"
        )
        own_evaluations = client.get(
            f"/api/v1/courses/{course_id}/evaluations/my/attempt/{attempt.id}"
        )
        submitted = client.post(
            f"/api/v1/attempts/{open_attempt.id}/unit/{course_id}/unit-type/course/submit",
            json={"type": "practice", "storedObjectId": str(uuid4())},
        )

    assert own_answers.status_code == 200, own_answers.text
    assert own_answers.json()["answers"] == attempt.answers
    assert history.status_code == 200, history.text
    assert history.json()["items"][0]["title"] == "Pinned v1 title"
    attempt_repo.read_member_unit_attempts.assert_awaited_once()
    assert own_evaluations.status_code == 200, own_evaluations.text
    assert own_evaluations.json()["items"][0]["score"] == 9
    evaluation_repo.read_attempt_evaluations.assert_awaited_once()
    assert submitted.status_code == 202, submitted.text
    submit_spy.assert_awaited_once()

    attempt_repo.update.assert_awaited_once()
    session.assert_awaited_once()

    app.dependency_overrides[get_current_identity] = lambda: replace(
        identity, organization_id=uuid4()
    )
    with TestClient(app) as client:
        чужая_организация = client.get(f"/api/v1/attempts/{attempt.id}/my/courses/{course_id}")
    assert чужая_организация.status_code == 403

    app.dependency_overrides[get_current_identity] = lambda: identity
    member_repo.read_active_student_for_course.return_value = replace(member, id=uuid4())
    with TestClient(app) as client:
        чужая = client.get(f"/api/v1/attempts/{attempt.id}/my/courses/{course_id}")
    assert чужая.status_code == 403

    member_repo.read_active_student_for_course.return_value = member
    program_repo.read.return_value = _program(uuid4(), program_v1, CourseVersionStatus.ARCHIVED)
    with TestClient(app) as client:
        другой_курс = client.get(f"/api/v1/attempts/{attempt.id}/my/courses/{course_id}")
    assert другой_курс.status_code == 404

    program_repo.read.return_value = _program(course_id, program_v1, CourseVersionStatus.ARCHIVED)
    version_repo.read_with_assignment_id.return_value = None
    with TestClient(app) as client:
        неверная_редакция = client.get(f"/api/v1/attempts/{attempt.id}/my/courses/{course_id}")
    assert неверная_редакция.status_code == 404

    attempt_repo.read.return_value = None
    version_repo.read_with_assignment_id.return_value = SimpleNamespace(
        id=attempt.version_id, assignment_id=assignment.id
    )
    with TestClient(app) as client:
        удалённая_попытка = client.get(f"/api/v1/attempts/{attempt.id}/my/courses/{course_id}")
    assert удалённая_попытка.status_code == 404


def test_real_assignment_version_http_router_serializes_student_and_teacher_responses():
    app = FastAPI()
    app.include_router(version_router)
    assignment_id, version_id = uuid4(), uuid4()
    payload = {
        "id": version_id,
        "created_at": datetime.now(UTC),
        "updated_at": datetime.now(UTC),
        "assignment_id": assignment_id,
        "version": 2,
        "title": "Task",
        "description": "",
        "rules": {
            "required": True,
            "maxScore": 10,
            "minScore": 5,
            "maxAttempts": 3,
        },
        "content": _content(),
    }
    app.dependency_overrides[read_student_version] = lambda: MemberVersionResponse(**payload)
    app.dependency_overrides[read_teacher_version] = lambda: VersionResponse(**payload)
    client = TestClient(app)
    try:
        student_response = client.get(f"/assignments/{assignment_id}/versions/{version_id}/member")
        teacher_response = client.get(f"/assignments/{assignment_id}/versions/{version_id}")
        assert student_response.status_code == 200, student_response.text
        assert teacher_response.status_code == 200, teacher_response.text
        assert student_response.json()["version"] == 2
        assert student_response.json()["rules"]["maxAttempts"] == 3
        assert not {"required", "maxScore", "minScore"} & set(student_response.json()["rules"])
        assert teacher_response.json()["rules"]["maxScore"] == 10
        assert teacher_response.json()["assignmentId"] == str(assignment_id)
    finally:
        client.close()


@pytest.mark.asyncio
async def test_assignment_version_read_for_course_sql_compiles_without_auto_correlation_error():
    session = AsyncMock()
    session.scalar.return_value = None
    repository = SqlAssignmentVersionRepository(session)

    assert await repository.read_for_course(uuid4(), uuid4()) is None
    statement = session.scalar.await_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())

    assert "course_versions.deleted_at IS NULL" in str(compiled)
    assert "assignments.deleted_at IS NULL" in str(compiled)


@pytest.mark.parametrize("unit_type", [UnitType.COURSE, UnitType.MODULE, UnitType.LESSON])
@pytest.mark.asyncio
async def test_attempt_lookup_filters_exact_unit_type(unit_type):
    session = AsyncMock()
    session.scalar.return_value = None
    repository = SqlAssignmentAttemptRepository(session)

    assert (
        await repository.read_in_progress_attempt(
            member_id=uuid4(),
            unit_id=uuid4(),
            unit_type=unit_type,
            assignment_type=AssignmentType.PRACTICE,
            course_version_id=uuid4(),
        )
        is None
    )
    statement = session.scalar.await_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "assignments.unit_type" in sql


@pytest.mark.parametrize("unit_type", [UnitType.COURSE, UnitType.MODULE, UnitType.LESSON])
@pytest.mark.asyncio
async def test_available_assignment_lookup_filters_exact_unit_type(unit_type):
    session = AsyncMock()
    session.scalars.return_value = type("Rows", (), {"all": lambda self: []})()
    repository = SqlAssignmentRepository(session)

    assert (
        await repository.list_ids_for_unit(
            uuid4(), uuid4(), uuid4(), unit_type, AssignmentType.PRACTICE
        )
        == []
    )
    statement = session.scalars.await_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "assignments.unit_type" in sql
    assert "course_versions.deleted_at IS NULL" in sql


def test_attempt_start_uses_selected_assignment_revision_rules_for_limits():
    now = datetime.now(UTC)
    revision = AssignmentVersion(
        assignment_id=uuid4(),
        version=4,
        title="Pinned v1 task",
        description="",
        content={},
        rules=VersionRules(
            available_from=now,
            due_at=now.replace(year=now.year + 1),
            time_limit_seconds=120,
            max_attempts=2,
            required=True,
            max_score=10,
            min_score=5,
        ).model_dump(mode="json"),
    )

    attempt = build_attempt(revision, uuid4(), number=2, now=now)

    assert attempt.assignment_id == revision.assignment_id
    assert attempt.version_id == revision.id
    assert attempt.expires_at is not None
    assert 0 < (attempt.expires_at - now).total_seconds() <= 120
    with pytest.raises(InvalidStateError):
        build_attempt(revision, attempt.member_id, number=3, now=now)


@pytest.mark.parametrize(
    "program_status", [CourseVersionStatus.PUBLISHED, CourseVersionStatus.ARCHIVED]
)
@pytest.mark.parametrize(
    "policy,ai_completed,allowed",
    [
        (AssignmentPolicy.TEACHER_ONLY, False, True),
        (AssignmentPolicy.AI_ONLY, False, False),
        (AssignmentPolicy.HYBRID, False, False),
        (AssignmentPolicy.HYBRID, True, True),
    ],
)
@pytest.mark.asyncio
async def test_manual_evaluation_obeys_pinned_program_policy(
    policy, ai_completed, allowed, program_status
):
    course_id, program_id, assignment_id, revision_id, member_id, teacher_id = (
        uuid4() for _ in range(6)
    )
    attempt = SimpleNamespace(
        id=uuid4(),
        assignment_id=assignment_id,
        version_id=revision_id,
        member_id=member_id,
        status=AttemptStatus.SUBMITTED,
        is_deleted=False,
    )
    assignment = SimpleNamespace(
        id=assignment_id,
        course_version_id=program_id,
        unit_id=course_id,
        unit_type=UnitType.COURSE,
        is_deleted=False,
        type=AssignmentType.PRACTICE,
    )
    revision = SimpleNamespace(
        id=revision_id,
        assignment_id=assignment_id,
        is_deleted=False,
        rules=VersionRules(required=True, max_score=10, min_score=5).model_dump(mode="json"),
    )
    member = SimpleNamespace(
        id=member_id,
        course_id=course_id,
        course_version_id=program_id,
        role=MemberRole.STUDENT,
        is_deleted=False,
    )
    attempt_repo, assignment_repo, version_repo, evaluation_repo = (AsyncMock() for _ in range(4))
    program_repo, member_repo, course_repo, module_repo, lesson_repo = (
        AsyncMock() for _ in range(5)
    )
    transaction = AsyncMock()
    attempt_repo.read.return_value = attempt
    assignment_repo.read.return_value = assignment
    evaluation_repo.exist_with_examiner_and_attempt.return_value = False
    evaluation_repo.find_completed.return_value = [SimpleNamespace()] if ai_completed else []
    evaluation_repo.read_attempt_evaluations.return_value = create_page(
        OffsetPagination(page=1, size=10), [], total=0
    )
    version_repo.read_with_assignment_id.return_value = revision
    program_repo.read.return_value = SimpleNamespace(
        id=program_id,
        course_id=course_id,
        is_deleted=False,
        status=program_status,
    )
    member_repo.read.return_value = member
    course_repo.read_course_ownership.return_value = (course_id, teacher_id, None)
    course_repo.read_assignment_settings_for_version.return_value = SimpleNamespace(
        evaluation_policy=policy
    )

    kwargs = dict(
        uid=course_id,
        attempt_id=attempt.id,
        dto=CreateEvaluationDTO(result=EvaluationResult.PASSED, score=8, feedback="ok"),
        identity=SimpleNamespace(id=teacher_id),
        attempt_repo=attempt_repo,
        version_repo=version_repo,
        evaluation_repo=evaluation_repo,
        transaction=transaction,
        assignment_repo=assignment_repo,
        program_repo=program_repo,
        member_repo=member_repo,
        course_repo=course_repo,
        module_repo=module_repo,
        lesson_repo=lesson_repo,
    )
    if not allowed:
        with pytest.raises(ForbiddenError):
            await create_evaluation(**kwargs)
        if policy is AssignmentPolicy.HYBRID:
            evaluation_repo.find_completed.assert_awaited_once_with(attempt.id, ExaminerType.AI)
        else:
            evaluation_repo.find_completed.assert_not_awaited()
        evaluation_repo.exist_with_examiner_and_attempt.assert_not_awaited()
        evaluation_repo.create.assert_not_awaited()
        transaction.assert_not_awaited()
        return

    result = await create_evaluation(**kwargs)
    if policy is AssignmentPolicy.HYBRID:
        evaluation_repo.find_completed.assert_awaited_once_with(attempt.id, ExaminerType.AI)
    else:
        evaluation_repo.find_completed.assert_not_awaited()
    assert result.score == 8
    evaluation_repo.create.assert_awaited_once()
    transaction.assert_awaited_once()


@pytest.mark.asyncio
async def test_teacher_attempt_guard_rejects_foreign_course_before_evaluation_write():

    attempt_id, course_id, other_course, program_id, assignment_id, revision_id, member_id = (
        uuid4() for _ in range(7)
    )
    attempt = SimpleNamespace(
        id=attempt_id,
        assignment_id=assignment_id,
        version_id=revision_id,
        member_id=member_id,
        status=AttemptStatus.SUBMITTED,
        is_deleted=False,
    )
    assignment = SimpleNamespace(
        id=assignment_id,
        course_version_id=program_id,
        unit_id=other_course,
        unit_type=UnitType.COURSE,
        is_deleted=False,
        type=AssignmentType.PRACTICE,
    )
    attempt_repo, assignment_repo, version_repo, evaluation_repo = (AsyncMock() for _ in range(4))
    program_repo, member_repo, course_repo, module_repo, lesson_repo = (
        AsyncMock() for _ in range(5)
    )
    transaction = AsyncMock()
    attempt_repo.read.return_value = attempt
    assignment_repo.read.return_value = assignment
    version_repo.read_with_assignment_id.return_value = SimpleNamespace(
        id=revision_id,
        assignment_id=assignment_id,
        is_deleted=False,
        rules=VersionRules(required=True, max_score=10, min_score=0).model_dump(mode="json"),
    )
    program_repo.read.return_value = SimpleNamespace(
        id=program_id,
        course_id=course_id,
        is_deleted=False,
        status=CourseVersionStatus.ARCHIVED,
    )

    with pytest.raises(NotFoundError):
        await create_evaluation(
            uid=course_id,
            attempt_id=attempt_id,
            dto=CreateEvaluationDTO(result=EvaluationResult.PASSED, score=8, feedback="ok"),
            identity=SimpleNamespace(id=uuid4()),
            attempt_repo=attempt_repo,
            version_repo=version_repo,
            evaluation_repo=evaluation_repo,
            transaction=transaction,
            assignment_repo=assignment_repo,
            program_repo=program_repo,
            member_repo=member_repo,
            course_repo=course_repo,
            module_repo=module_repo,
            lesson_repo=lesson_repo,
        )
    evaluation_repo.exist_with_examiner_and_attempt.assert_not_awaited()
    evaluation_repo.create.assert_not_awaited()
    transaction.assert_not_awaited()


@pytest.mark.asyncio
async def test_update_evaluation_rejects_non_author_without_write_or_event():
    now = datetime.now(UTC)
    author_id, other_teacher = uuid4(), uuid4()
    evaluation = AssignmentEvaluation(
        attempt_id=uuid4(),
        examiner_type=ExaminerType.TEACHER,
        examiner_id=author_id,
        status=EvaluationStatus.COMPLETED,
        result=EvaluationResult.FAILED,
        score=2,
        feedback="initial",
        completed_at=now,
    )
    evaluation_repo, attempt_repo, version_repo, assignment_repo = (AsyncMock() for _ in range(4))
    program_repo, member_repo, course_repo, module_repo, lesson_repo = (
        AsyncMock() for _ in range(5)
    )
    transaction = AsyncMock()
    evaluation_repo.read.return_value = evaluation

    with pytest.raises(ForbiddenError):
        await update_evaluation(
            uid=uuid4(),
            identity=SimpleNamespace(id=other_teacher),
            evaluation_id=evaluation.id,
            repo=evaluation_repo,
            dto=UpdateEvaluationDTO(score=8, feedback="changed"),
            attempt_repo=attempt_repo,
            version_repo=version_repo,
            transaction=transaction,
            assignment_repo=assignment_repo,
            program_repo=program_repo,
            member_repo=member_repo,
            course_repo=course_repo,
            module_repo=module_repo,
            lesson_repo=lesson_repo,
        )
    evaluation_repo.update.assert_not_awaited()
    attempt_repo.read.assert_not_awaited()
    transaction.assert_not_awaited()


def test_teacher_get_evaluation_http_checks_url_course_chain():
    app = FastAPI()
    setup_exception_handlers(app)
    app.include_router(evaluation_router, prefix="/api/v1")
    app.include_router(attempt_router, prefix="/api/v1")
    course_id, program_id, assignment_id, revision_id, member_id = (uuid4() for _ in range(5))
    evaluation = AssignmentEvaluation(
        attempt_id=uuid4(),
        examiner_type=ExaminerType.TEACHER,
        examiner_id=uuid4(),
        status=EvaluationStatus.COMPLETED,
        result=EvaluationResult.PASSED,
        score=8,
        feedback="checked",
        completed_at=datetime.now(UTC),
    )
    attempt_repo, assignment_repo, version_repo, evaluation_repo = (AsyncMock() for _ in range(4))
    program_repo, member_repo, course_repo, module_repo, lesson_repo = (
        AsyncMock() for _ in range(5)
    )
    attempt_repo.read.return_value = SimpleNamespace(
        id=evaluation.attempt_id,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        assignment_id=assignment_id,
        version_id=revision_id,
        member_id=member_id,
        attempt=1,
        status=AttemptStatus.SUBMITTED,
        answers={"answer": "test"},
        expires_at=None,
        is_deleted=False,
    )
    assignment_repo.read.return_value = SimpleNamespace(
        id=assignment_id,
        course_version_id=program_id,
        unit_id=course_id,
        unit_type=UnitType.COURSE,
        type=AssignmentType.PRACTICE,
        is_deleted=False,
    )
    version_repo.read_with_assignment_id.return_value = SimpleNamespace(
        id=revision_id,
        assignment_id=assignment_id,
        is_deleted=False,
        rules=VersionRules(required=True, max_score=10, min_score=5).model_dump(mode="json"),
    )
    program_repo.read.return_value = SimpleNamespace(
        id=program_id,
        course_id=course_id,
        is_deleted=False,
        status=CourseVersionStatus.ARCHIVED,
    )
    member_repo.read.return_value = SimpleNamespace(
        id=member_id,
        course_id=course_id,
        course_version_id=program_id,
        role=MemberRole.STUDENT,
        is_deleted=False,
    )
    course_repo.read_course_ownership.return_value = (course_id, uuid4(), None)
    evaluation_repo.read.return_value = evaluation
    evaluation_repo.exist_with_examiner_and_attempt.return_value = False
    evaluation_repo.read_attempt_evaluations.return_value = create_page(
        OffsetPagination(page=1, size=10), [evaluation], total=1
    )
    course_repo.read_assignment_settings_for_version.return_value = SimpleNamespace(
        evaluation_policy=AssignmentPolicy.TEACHER_ONLY
    )
    transaction = AsyncMock()
    stored_evaluations = [evaluation]

    async def store_evaluation(value):
        stored_evaluations.append(value)
        evaluation_repo.read.return_value = value

    evaluation_repo.create.side_effect = store_evaluation
    evaluation_repo.update.side_effect = lambda value: setattr(
        evaluation_repo, "read.return_value", value
    )

    async def allow_access():
        return None

    for route in app.routes:
        if getattr(route, "path", "").startswith(("/api/v1/courses/", "/api/v1/attempts/")):
            for dependency in route.dependant.dependencies:
                app.dependency_overrides[dependency.call] = allow_access

    organization_id, teacher_id = uuid4(), uuid4()
    teacher_identity = Identity(
        id=teacher_id,
        type=IdentityType.USER,
        organization_id=organization_id,
        permissions=frozenset({READ_REVIEW.code, REVIEW.code}),
    )

    async def get_evaluation_dependency(evaluation_id: UUID, uid: UUID):
        return await read_evaluation(
            evaluation_id=evaluation_id,
            uid=uid,
            repo=evaluation_repo,
            attempt_repo=attempt_repo,
            assignment_repo=assignment_repo,
            version_repo=version_repo,
            program_repo=program_repo,
            member_repo=member_repo,
            course_repo=course_repo,
            module_repo=module_repo,
            lesson_repo=lesson_repo,
        )

    async def list_evaluations_dependency(attempt_id: UUID, uid: UUID):
        return await read_evaluations(
            attempt_id=attempt_id,
            uid=uid,
            evaluation_repo=evaluation_repo,
            attempt_repo=attempt_repo,
            assignment_repo=assignment_repo,
            version_repo=version_repo,
            program_repo=program_repo,
            member_repo=member_repo,
            course_repo=course_repo,
            module_repo=module_repo,
            lesson_repo=lesson_repo,
            pagination=OffsetPagination(page=1, size=10),
        )

    async def create_evaluation_dependency(uid: UUID, attempt_id: UUID, dto: CreateEvaluationDTO):
        return await create_evaluation(
            uid=uid,
            attempt_id=attempt_id,
            dto=dto,
            identity=teacher_identity,
            attempt_repo=attempt_repo,
            version_repo=version_repo,
            evaluation_repo=evaluation_repo,
            transaction=transaction,
            assignment_repo=assignment_repo,
            program_repo=program_repo,
            member_repo=member_repo,
            course_repo=course_repo,
            module_repo=module_repo,
            lesson_repo=lesson_repo,
        )

    async def update_evaluation_dependency(
        uid: UUID, evaluation_id: UUID, dto: UpdateEvaluationDTO
    ):
        return await update_evaluation(
            uid=uid,
            identity=teacher_identity,
            evaluation_id=evaluation_id,
            repo=evaluation_repo,
            dto=dto,
            attempt_repo=attempt_repo,
            version_repo=version_repo,
            transaction=transaction,
            assignment_repo=assignment_repo,
            program_repo=program_repo,
            member_repo=member_repo,
            course_repo=course_repo,
            module_repo=module_repo,
            lesson_repo=lesson_repo,
        )

    app.dependency_overrides[read_evaluation] = get_evaluation_dependency
    app.dependency_overrides[read_evaluations] = list_evaluations_dependency
    app.dependency_overrides[create_evaluation] = create_evaluation_dependency
    app.dependency_overrides[update_evaluation] = update_evaluation_dependency
    course_repo.read_course_organization_id.return_value = organization_id
    member_repo.read_role.return_value = MemberRole.TEACHER
    member_repo.read.return_value = SimpleNamespace(
        id=member_id,
        course_id=course_id,
        course_version_id=program_id,
        role=MemberRole.STUDENT,
        is_deleted=False,
    )
    app.dependency_overrides[_course_provider] = lambda: course_repo
    app.dependency_overrides[_member_provider] = lambda: member_repo
    app.dependency_overrides[_attempt_provider] = lambda: attempt_repo
    app.dependency_overrides[_assignment_provider] = lambda: assignment_repo
    app.dependency_overrides[_program_provider] = lambda: program_repo
    app.dependency_overrides[_version_provider] = lambda: version_repo
    app.dependency_overrides[_module_provider] = lambda: module_repo
    app.dependency_overrides[_lesson_provider] = lambda: lesson_repo
    app.dependency_overrides[get_current_identity] = lambda: teacher_identity
    attempt_repo.read_course_attempts.return_value = create_page(
        OffsetPagination(page=1, size=10),
        [
            SimpleNamespace(
                id=evaluation.attempt_id,
                assignment_id=assignment_id,
                version_id=revision_id,
                member_id=member_id,
                course_version_id=program_id,
                course_version=1,
            )
        ],
        total=1,
    )
    with TestClient(app) as client:
        response = client.get(f"/api/v1/courses/{course_id}/evaluations/{evaluation.id}")
        teacher_attempt = client.get(
            f"/api/v1/attempts/{evaluation.attempt_id}/courses/{course_id}"
        )
        queue = client.get(f"/api/v1/attempts/courses/{course_id}?needs_review=true")
    assert response.status_code == 200, response.text
    assert response.json()["score"] == 8
    assert teacher_attempt.status_code == 200, teacher_attempt.text
    assert teacher_attempt.json()["memberId"] == str(member_id)
    assert queue.status_code == 200, queue.text
    assert len(queue.json()["items"]) == 1
    assert queue.json()["items"][0]["courseVersionId"] == str(program_id)
    attempt_repo.read_course_attempts.assert_awaited_once_with(
        course_id=course_id,
        pagination=OffsetPagination(page=1, size=10),
        needs_review=True,
    )

    member_repo.read.return_value.course_version_id = uuid4()
    with TestClient(app) as client:
        mismatched_member_version = client.get(
            f"/api/v1/attempts/{evaluation.attempt_id}/courses/{course_id}"
        )
    assert mismatched_member_version.status_code == 404
    member_repo.read.return_value.course_version_id = program_id

    teacher_identity = replace(teacher_identity, organization_id=uuid4())
    with TestClient(app) as client:
        foreign_organization = client.get(
            f"/api/v1/courses/{course_id}/evaluations/{evaluation.id}"
        )
    assert foreign_organization.status_code == 403

    teacher_identity = replace(teacher_identity, organization_id=organization_id)
    program_repo.read.return_value.course_id = uuid4()
    with TestClient(app) as client:
        foreign_course = client.get(f"/api/v1/courses/{course_id}/evaluations/{evaluation.id}")
    assert foreign_course.status_code == 404
    program_repo.read.return_value.course_id = course_id

    with TestClient(app) as client:
        listed = client.get(
            f"/api/v1/courses/{course_id}/evaluations/attempt/{evaluation.attempt_id}"
        )
    assert listed.status_code == 200, listed.text
    assert len(listed.json()["items"]) == 1

    payload = {"result": "passed", "score": 8, "feedback": "teacher review"}
    with TestClient(app) as client:
        created = client.post(
            f"/api/v1/courses/{course_id}/evaluations/{evaluation.attempt_id}", json=payload
        )
    assert created.status_code == 201, created.text
    assert len(stored_evaluations) == 2
    evaluation_repo.create.assert_awaited_once()
    transaction.assert_awaited_once()
    created_id = created.json()["id"]

    with TestClient(app) as client:
        foreign_course_post = client.post(
            f"/api/v1/courses/{uuid4()}/evaluations/{evaluation.attempt_id}", json=payload
        )
    assert foreign_course_post.status_code == 404
    assert evaluation_repo.create.await_count == 1
    assert transaction.await_count == 1

    with TestClient(app) as client:
        changed = client.put(
            f"/api/v1/courses/{course_id}/evaluations/{created_id}",
            json={"score": 9, "feedback": "revised"},
        )
    assert changed.status_code == 200, changed.text
    assert changed.json()["score"] == 9
    evaluation_repo.update.assert_awaited_once()
    assert transaction.await_count == 2

    transaction.reset_mock()
    with TestClient(app) as client:
        over_max = client.post(
            f"/api/v1/courses/{course_id}/evaluations/{evaluation.attempt_id}",
            json={"result": "passed", "score": 11, "feedback": "too high"},
        )
    assert over_max.status_code == 400
    evaluation_repo.create.assert_awaited_once()
    transaction.assert_not_awaited()

    teacher_identity = replace(teacher_identity, id=uuid4())
    with TestClient(app) as client:
        not_author = client.put(
            f"/api/v1/courses/{course_id}/evaluations/{created_id}",
            json={"score": 7, "feedback": "unauthorized"},
        )
    assert not_author.status_code == 403
    assert evaluation_repo.update.await_count == 1
    transaction.assert_not_awaited()

    teacher_identity = replace(teacher_identity, id=stored_evaluations[-1].examiner_id)
    transaction.reset_mock()
    attempt_repo.read.return_value = None
    with TestClient(app) as client:
        foreign_attempt = client.post(
            f"/api/v1/courses/{course_id}/evaluations/{evaluation.attempt_id}", json=payload
        )
    assert foreign_attempt.status_code == 404
    evaluation_repo.create.assert_awaited_once()
    transaction.assert_not_awaited()

    attempt_repo.read.return_value = SimpleNamespace(
        id=evaluation.attempt_id,
        assignment_id=assignment_id,
        version_id=revision_id,
        member_id=member_id,
        status=AttemptStatus.SUBMITTED,
        is_deleted=False,
    )
    version_repo.read_with_assignment_id.return_value = None
    with TestClient(app) as client:
        wrong_revision = client.post(
            f"/api/v1/courses/{course_id}/evaluations/{evaluation.attempt_id}", json=payload
        )
    assert wrong_revision.status_code == 404
    evaluation_repo.create.assert_awaited_once()
    transaction.assert_not_awaited()

    version_repo.read_with_assignment_id.return_value = SimpleNamespace(
        id=revision_id,
        assignment_id=assignment_id,
        is_deleted=False,
        rules=VersionRules(required=True, max_score=10, min_score=5).model_dump(mode="json"),
    )
    attempt_repo.read.return_value.status = AttemptStatus.IN_PROGRESS
    with TestClient(app) as client:
        invalid_state = client.post(
            f"/api/v1/courses/{course_id}/evaluations/{evaluation.attempt_id}", json=payload
        )
    assert invalid_state.status_code == 409
    evaluation_repo.create.assert_awaited_once()
    transaction.assert_not_awaited()

    attempt_repo.read.return_value.status = AttemptStatus.SUBMITTED
    program_repo.read.return_value.status = CourseVersionStatus.DRAFT
    with TestClient(app) as client:
        draft_program = client.post(
            f"/api/v1/courses/{course_id}/evaluations/{evaluation.attempt_id}", json=payload
        )
    assert draft_program.status_code == 404
    evaluation_repo.create.assert_awaited_once()
    transaction.assert_not_awaited()

    program_repo.read.return_value.status = CourseVersionStatus.ARCHIVED
    deleted_evaluation = stored_evaluations[-1]
    deleted_evaluation.deleted_at = datetime.now(UTC)
    evaluation_repo.read.return_value = deleted_evaluation
    with TestClient(app) as client:
        soft_deleted = client.put(
            f"/api/v1/courses/{course_id}/evaluations/{created_id}",
            json={"score": 7, "feedback": "not live"},
        )
    assert soft_deleted.status_code == 404
    assert evaluation_repo.update.await_count == 1
    transaction.assert_not_awaited()
