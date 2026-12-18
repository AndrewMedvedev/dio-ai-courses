import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from src.courses.application.catalog.dtos.lesson import CopyLessonDTO
from src.courses.application.catalog.services.material_copy import copy_lesson
from src.courses.domain.catalog.entities import Course, CourseVersion
from src.courses.domain.catalog.enums import CourseVersionStatus, DifficultyLevel


def _context():
    course_id, version_id, module_id, lesson_id = (uuid4() for _ in range(4))
    course_repo, version_repo = AsyncMock(), AsyncMock()
    lesson_repo, module_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(creator_id=uuid4(), organization_id=uuid4())
    draft = CourseVersion(
        id=version_id,
        course_id=course_id,
        version=2,
        title="Draft",
        description="",
        difficulty=DifficultyLevel.BEGINNER,
        tags=[],
        status=CourseVersionStatus.DRAFT,
    )
    version_repo.lock_for_update.return_value = draft
    version_repo.read_for_course.return_value = draft
    lesson_repo.read_course_ownership.return_value = (course_id, uuid4(), version_id)
    module_repo.read_course_ownership.return_value = (course_id, uuid4(), version_id)
    dto = CopyLessonDTO(source_lesson_id=lesson_id, target_module_id=module_id)
    return course_id, version_id, dto, course_repo, version_repo, lesson_repo, module_repo, session


def test_copy_lesson_rolls_back_repository_failure_and_response_validation_before_commit():
    async def run():
        args = _context()
        (
            course_id,
            version_id,
            dto,
            course_repo,
            version_repo,
            lesson_repo,
            module_repo,
            session,
        ) = args
        lesson_repo.copy_to_draft.side_effect = ValueError("revision missing")
        with pytest.raises(ValueError, match="revision missing"):
            await copy_lesson(
                course_id,
                version_id,
                dto,
                course_repo=course_repo,
                version_repo=version_repo,
                lesson_repo=lesson_repo,
                module_repo=module_repo,
                session=session,
            )
        session.rollback.assert_awaited_once()
        session.commit.assert_not_awaited()

        session.reset_mock()
        lesson_repo.copy_to_draft.side_effect = None
        lesson_repo.copy_to_draft.return_value = SimpleNamespace(id=uuid4())
        with pytest.raises(ValidationError):
            await copy_lesson(
                course_id,
                version_id,
                dto,
                course_repo=course_repo,
                version_repo=version_repo,
                lesson_repo=lesson_repo,
                module_repo=module_repo,
                session=session,
            )
        session.rollback.assert_awaited_once()
        session.commit.assert_not_awaited()

    asyncio.run(run())
