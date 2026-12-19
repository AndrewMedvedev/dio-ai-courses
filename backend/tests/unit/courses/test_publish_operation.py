import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from src.courses.application.catalog.services.versioning import CourseVersioningService
from src.courses.domain.catalog.entities import Course, CourseVersion
from src.courses.domain.catalog.enums import CourseVersionStatus, DifficultyLevel


def _version(course_id, number, status, *, published_at=None):
    return CourseVersion(
        course_id=course_id,
        version=number,
        title=f"v{number}",
        description="",
        difficulty=DifficultyLevel.BEGINNER,
        tags=[],
        course_settings={"completion_policy": "all_lessons"},
        assignment_settings={},
        status=status,
        published_at=published_at,
    )


def _readiness():
    return {
        "modules": 1,
        "lessons": 1,
        "empty_modules": 0,
        "draft_assignments": 0,
        "missing_practice": 0,
        "missing_tests": 0,
        "invalid_assignments": 0,
    }


@pytest.mark.asyncio
async def test_first_publish_sets_pointer_and_commits_without_archiving():
    course_id = uuid4()
    target = _version(course_id, 1, CourseVersionStatus.DRAFT)
    course = Course(creator_id=uuid4(), organization_id=uuid4())
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = course
    version_repo.lock_for_update.return_value = target
    version_repo.publish_readiness.return_value = _readiness()
    version_repo.published.return_value = None

    result = await CourseVersioningService(course_repo, version_repo, session).publish(
        course_id, target.id
    )

    assert result.status is CourseVersionStatus.PUBLISHED
    assert result.published_at is not None
    assert course.published_version_id == target.id
    version_repo.update.assert_awaited_once_with(target)
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_publish_next_preserves_previous_timestamp():
    course_id = uuid4()
    first_time = datetime(2025, 1, 2, tzinfo=UTC)
    previous = _version(course_id, 1, CourseVersionStatus.PUBLISHED, published_at=first_time)
    target = _version(course_id, 2, CourseVersionStatus.DRAFT)
    course = Course(creator_id=uuid4(), organization_id=uuid4(), published_version_id=previous.id)

    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = course
    version_repo.lock_for_update.return_value = target
    version_repo.publish_readiness.return_value = _readiness()
    version_repo.published.return_value = previous

    result = await CourseVersioningService(course_repo, version_repo, session).publish(
        course_id, target.id
    )

    assert result is target
    assert previous.status is CourseVersionStatus.ARCHIVED
    assert previous.published_at == first_time
    assert target.status is CourseVersionStatus.PUBLISHED
    assert target.published_at is not None
    assert course.published_version_id == target.id

    session.commit.assert_awaited_once()
    version_repo.update.assert_awaited()
    course_repo.update.assert_awaited_once_with(course)


@pytest.mark.asyncio
async def test_repeated_current_publish_is_read_only_idempotent():
    course_id = uuid4()
    published_at = datetime(2025, 2, 3, tzinfo=UTC)
    target = _version(course_id, 1, CourseVersionStatus.PUBLISHED, published_at=published_at)
    course, version_repo, course_repo, session = (
        Course(creator_id=uuid4(), organization_id=uuid4(), published_version_id=target.id),
        AsyncMock(),
        AsyncMock(),
        AsyncMock(),
    )
    course_repo.lock_for_update.return_value = course
    version_repo.lock_for_update.return_value = target

    result = await CourseVersioningService(course_repo, version_repo, session).publish(
        course_id, target.id
    )

    assert result is target
    assert result.published_at == published_at
    version_repo.publish_readiness.assert_not_awaited()
    version_repo.published.assert_not_awaited()
    version_repo.update.assert_not_awaited()
    course_repo.update.assert_not_awaited()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_publish_failure_after_archiving_previous_rolls_back_and_retry_is_safe():
    course_id = uuid4()
    first_time = datetime(2025, 1, 2, tzinfo=UTC)
    previous = _version(course_id, 1, CourseVersionStatus.PUBLISHED, published_at=first_time)
    target = _version(course_id, 2, CourseVersionStatus.DRAFT)
    course = Course(creator_id=uuid4(), organization_id=uuid4(), published_version_id=previous.id)
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = course
    version_repo.lock_for_update.return_value = target
    version_repo.publish_readiness.return_value = _readiness()
    version_repo.published.return_value = previous
    version_repo.update.side_effect = [
        None,
        RuntimeError("target update failed after archive flush"),
        None,
        None,
    ]
    service = CourseVersioningService(course_repo, version_repo, session)

    with pytest.raises(RuntimeError, match="target update failed after archive flush"):
        await service.publish(course_id, target.id)

    assert version_repo.update.await_count == 2
    assert version_repo.update.await_args_list[0].args[0] is previous
    assert version_repo.update.await_args_list[1].args[0] is target
    session.flush.assert_awaited_once()
    assert previous.status is CourseVersionStatus.ARCHIVED
    assert previous.published_at == first_time
    assert target.status is CourseVersionStatus.PUBLISHED
    assert target.published_at is not None
    assert course.published_version_id == target.id
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()

    session.rollback.reset_mock()
    previous.status = CourseVersionStatus.PUBLISHED
    target.status = CourseVersionStatus.DRAFT
    target.published_at = None
    course.published_version_id = previous.id
    result = await service.publish(course_id, target.id)
    assert result.status is CourseVersionStatus.PUBLISHED
    assert previous.published_at == first_time
    assert course.published_version_id == target.id
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_publish_cancellation_rolls_back_before_commit():
    course_id = uuid4()
    previous = _version(course_id, 1, CourseVersionStatus.PUBLISHED)
    target = _version(course_id, 2, CourseVersionStatus.DRAFT)
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(
        creator_id=uuid4(), organization_id=uuid4(), published_version_id=previous.id
    )
    version_repo.lock_for_update.return_value = target
    version_repo.publish_readiness.return_value = _readiness()
    version_repo.published.return_value = previous
    session.flush.side_effect = asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        await CourseVersioningService(course_repo, version_repo, session).publish(
            course_id, target.id
        )

    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()
    assert target.status is CourseVersionStatus.DRAFT
    assert previous.status is CourseVersionStatus.ARCHIVED


@pytest.mark.asyncio
async def test_publish_rejects_archived_course_without_writes():
    course_id = uuid4()
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(
        creator_id=uuid4(), organization_id=uuid4(), archived_at=datetime.now(UTC)
    )
    service = CourseVersioningService(course_repo, version_repo, session)

    with pytest.raises(ValueError, match="archived course"):
        await service.publish(course_id, uuid4())
    version_repo.lock_for_update.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_publish_rejects_archived_version_on_active_course():
    course_id = uuid4()
    target = _version(course_id, 1, CourseVersionStatus.ARCHIVED)
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(creator_id=uuid4(), organization_id=uuid4())
    version_repo.lock_for_update.return_value = target
    service = CourseVersioningService(course_repo, version_repo, session)

    with pytest.raises(ValueError, match="Only a draft course version"):
        await service.publish(course_id, target.id)

    version_repo.publish_readiness.assert_not_awaited()
    version_repo.update.assert_not_awaited()
    course_repo.update.assert_not_awaited()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()
