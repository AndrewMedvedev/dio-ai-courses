from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from src.courses.application.catalog.services.versioning import CourseVersioningService
from src.courses.domain.catalog.entities import Course, CourseVersion
from src.courses.domain.catalog.enums import CourseVersionStatus, DifficultyLevel


@pytest.mark.parametrize(
    ("practice_enabled", "tests_enabled", "readiness", "message"),
    [
        (True, True, {"missing_practice": 1}, "practice assignment"),
        (True, True, {"missing_tests": 1}, "test assignment"),
        (True, True, {"invalid_assignments": 1}, "active unit"),
        (False, True, {"missing_tests": 1}, "test assignment"),
        (True, False, {"missing_practice": 1}, "practice assignment"),
        (False, False, {"missing_practice": 0, "missing_tests": 0}, None),
    ],
)
@pytest.mark.asyncio
async def test_publish_readiness_rejections_have_no_write_or_previous_version_change(
    practice_enabled, tests_enabled, readiness, message
):
    course_id = uuid4()
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(
        creator_id=uuid4(), organization_id=uuid4(), published_version_id=uuid4()
    )
    target = CourseVersion(
        course_id=course_id,
        version=2,
        title="Draft",
        description="",
        difficulty=DifficultyLevel.BEGINNER,
        tags=[],
        status=CourseVersionStatus.DRAFT,
        assignment_settings={
            "practice_enabled": practice_enabled,
            "tests_enabled": tests_enabled,
        },
    )
    version_repo.lock_for_update.return_value = target
    version_repo.publish_readiness.return_value = {
        "modules": 1,
        "lessons": 1,
        "empty_modules": 0,
        "draft_assignments": 0,
        "missing_practice": 0,
        "missing_tests": 0,
        "invalid_assignments": 0,
        **readiness,
    }

    service = CourseVersioningService(course_repo, version_repo, session)
    if message:
        with pytest.raises(ValueError, match=message):
            await service.publish(course_id, target.id)
    else:
        previous = CourseVersion(
            course_id=course_id,
            version=1,
            title="Published",
            description="",
            difficulty=DifficultyLevel.BEGINNER,
            tags=[],
            status=CourseVersionStatus.PUBLISHED,
        )
        version_repo.published.return_value = previous
        await service.publish(course_id, target.id)
        assert previous.status is CourseVersionStatus.ARCHIVED

    version_repo.publish_readiness.assert_awaited_once_with(
        target.id,
        practice_enabled=practice_enabled,
        tests_enabled=tests_enabled,
    )
    if message:
        version_repo.published.assert_not_awaited()
        version_repo.update.assert_not_awaited()
        course_repo.update.assert_not_awaited()
        session.commit.assert_not_awaited()
        session.rollback.assert_awaited_once()
