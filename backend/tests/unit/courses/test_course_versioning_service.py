import asyncio
from datetime import UTC, datetime
from itertools import product
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from ddf.application.exceptions import NotFoundError
from pydantic import ValidationError

from src.courses.application.catalog.dtos.course import CreateCourseDTO
from src.courses.application.catalog.dtos.settings import (
    AssignmentSettingsDTO,
    AssignmentSettingsUpdateDTO,
    CourseAvailabilityUpdateDTO,
    CourseSettingsDTO,
    CourseSettingsUpdateDTO,
)
from src.courses.application.catalog.dtos.version import (
    CourseVersionResponse,
    CreateCourseVersionDTO,
    UpdateCourseVersionDTO,
)
from src.courses.application.catalog.services.versioning import CourseVersioningService
from src.courses.domain.catalog.entities import Course, CourseVersion
from src.courses.domain.catalog.enums import (
    CourseVersionStatus,
    DifficultyLevel,
)


def _version(course_id, number, status=CourseVersionStatus.DRAFT, **kwargs):
    values = {
        "title": "Course program",
        "description": "Description",
        "difficulty": DifficultyLevel.BEGINNER,
        "tags": ["python"],
        **kwargs,
    }
    return CourseVersion(course_id=course_id, version=number, status=status, **values)


@pytest.mark.asyncio
async def test_manual_create_persists_owner_and_first_draft_atomically():
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    creator_id, organization_id = uuid4(), uuid4()
    service = CourseVersioningService(course_repo, version_repo, session)

    course, version = await service.create_course(
        CreateCourseVersionDTO(title="Intro", description="Course"), creator_id, organization_id
    )

    assert course.creator_id == creator_id
    assert course.organization_id == organization_id
    assert course.published_version_id is None
    assert version.course_id == course.id
    assert version.version == 1
    assert version.status is CourseVersionStatus.DRAFT
    assert version.published_at is None
    assert version.course_settings
    assert version.assignment_settings
    course_repo.create.assert_awaited_once_with(course)
    version_repo.create.assert_awaited_once_with(version)
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_manual_create_rolls_back_if_first_version_creation_fails():
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    version_repo.create.side_effect = RuntimeError("write failed")
    service = CourseVersioningService(course_repo, version_repo, session)

    with pytest.raises(RuntimeError, match="write failed"):
        await service.create_course(
            CreateCourseVersionDTO(title="Intro", description="Course"), uuid4(), uuid4()
        )

    course_repo.create.assert_awaited_once()
    version_repo.create.assert_awaited_once()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_empty_version_after_published_version_gets_next_number_and_no_clone():
    course_id = uuid4()
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    published_v1 = _version(course_id, 1, CourseVersionStatus.PUBLISHED)
    course_repo.lock_for_update.return_value = Course(
        creator_id=uuid4(),
        organization_id=uuid4(),
        published_version_id=published_v1.id,
    )
    version_repo.working.return_value = None
    version_repo.next_number.return_value = 2
    service = CourseVersioningService(course_repo, version_repo, session)

    result = await service.create_draft(
        course_id,
        CreateCourseVersionDTO(
            title="Blank v2", description="New structure", source_version_id=None
        ),
    )

    assert result.version == 2
    assert result.status is CourseVersionStatus.DRAFT
    assert result.modules == []
    assert course_repo.lock_for_update.return_value.published_version_id == published_v1.id
    version_repo.clone_structure.assert_not_awaited()
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_clone_rejects_inherited_temporary_signed_image_url_without_write():
    course_id = uuid4()
    source = _version(
        course_id,
        1,
        CourseVersionStatus.PUBLISHED,
        image_url="https://cdn.example/image.png?X-Amz-Signature=temporary",
    )
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(creator_id=uuid4(), organization_id=uuid4())
    version_repo.read_for_course.return_value = source
    version_repo.working.return_value = None
    service = CourseVersioningService(course_repo, version_repo, session)

    with pytest.raises(ValueError, match="Temporary signed image URLs"):
        await service.create_draft(
            course_id,
            CreateCourseVersionDTO(sourceVersionId=source.id),
        )

    version_repo.create.assert_not_awaited()
    version_repo.clone_structure.assert_not_awaited()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.parametrize(
    "payload",
    [
        {"copyModules": True},
        {"copyLessons": False},
        {"copyContent": True},
        {"copyAssignments": False},
        {"copySettings": True},
    ],
)
@pytest.mark.asyncio
async def test_explicit_copy_flags_without_source_are_rejected_without_write(payload):
    course_id = uuid4()
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(creator_id=uuid4(), organization_id=uuid4())
    version_repo.working.return_value = None
    service = CourseVersioningService(course_repo, version_repo, session)

    with pytest.raises(ValueError, match="Copy options require a source"):
        await service.create_draft(
            course_id,
            CreateCourseVersionDTO(title="Blank", **payload),
        )

    version_repo.create.assert_not_awaited()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("flags", "effective"),
    [
        ({"copyModules": False}, (False, False, False, True)),
        ({"copyLessons": False}, (True, False, False, True)),
        ({"copyContent": False}, (True, True, False, True)),
        ({"copyAssignments": False}, (True, True, True, False)),
        ({"copySettings": False}, (True, True, True, True)),
    ],
)
async def test_copy_flags_use_parent_aware_effective_defaults(flags, effective):
    course_id = uuid4()
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(creator_id=uuid4(), organization_id=uuid4())
    version_repo.read_for_course.return_value = _version(
        course_id, 1, CourseVersionStatus.ARCHIVED
    )
    version_repo.working.return_value = None
    version_repo.next_number.return_value = 2
    dto = CreateCourseVersionDTO.model_validate(
        {"sourceVersionId": str(version_repo.read_for_course.return_value.id), **flags}
    )
    await CourseVersioningService(course_repo, version_repo, session).create_draft(course_id, dto)
    kwargs = version_repo.clone_structure.await_args.kwargs
    assert (
        tuple(
            kwargs[key]
            for key in ("copy_modules", "copy_lessons", "copy_content", "copy_assignments")
        )
        == effective
    )
    created = version_repo.create.await_args.args[0]
    assert created.status is CourseVersionStatus.DRAFT
    assert created.published_at is None
    assert created.changelog is None


@pytest.mark.asyncio
async def test_mid_copy_failure_rolls_back_created_version_and_can_retry():
    course_id = uuid4()
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(creator_id=uuid4(), organization_id=uuid4())
    source = _version(course_id, 1, CourseVersionStatus.PUBLISHED)
    version_repo.read_for_course.return_value = source
    version_repo.working.return_value = None
    version_repo.next_number.return_value = 2
    version_repo.clone_structure.side_effect = [RuntimeError("assignment copy failed"), None]
    service = CourseVersioningService(course_repo, version_repo, session)
    dto = CreateCourseVersionDTO(source_version_id=source.id)

    with pytest.raises(RuntimeError, match="assignment copy failed"):
        await service.create_draft(course_id, dto)
    session.rollback.assert_awaited_once()
    session.commit.assert_not_awaited()

    session.rollback.reset_mock()
    result = await service.create_draft(course_id, dto)
    assert result.version == 2
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("copy_modules", "copy_lessons", "copy_content", "copy_assignments", "copy_settings"),
    list(product((False, True), repeat=5)),
)
async def test_every_explicit_copy_flag_combination_matches_parent_rules(
    copy_modules, copy_lessons, copy_content, copy_assignments, copy_settings
):
    course_id = uuid4()
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(creator_id=uuid4(), organization_id=uuid4())
    source = _version(course_id, 1, CourseVersionStatus.PUBLISHED)
    version_repo.read_for_course.return_value = source
    version_repo.working.return_value = None
    version_repo.next_number.return_value = 2
    values = (copy_modules, copy_lessons, copy_content, copy_assignments, copy_settings)
    payload = dict(
        zip(
            ("copyModules", "copyLessons", "copyContent", "copyAssignments", "copySettings"),
            values,
            strict=True,
        )
    )
    service = CourseVersioningService(course_repo, version_repo, session)
    invalid = (not copy_modules and copy_lessons) or (not copy_lessons and copy_content)
    if invalid:
        with pytest.raises(ValueError, match="requires"):
            await service.create_draft(
                course_id,
                CreateCourseVersionDTO.model_validate(
                    {"sourceVersionId": str(source.id), **payload}
                ),
            )
        version_repo.create.assert_not_awaited()
        session.rollback.assert_awaited_once()
        return

    await service.create_draft(
        course_id,
        CreateCourseVersionDTO.model_validate({"sourceVersionId": str(source.id), **payload}),
    )
    effective = version_repo.clone_structure.await_args.kwargs
    assert (
        effective["copy_modules"],
        effective["copy_lessons"],
        effective["copy_content"],
        effective["copy_assignments"],
    ) == values[:4]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [
        {"copyModules": False, "copyLessons": True},
        {"copyLessons": False, "copyContent": True},
        {"copyModules": False, "copyContent": True},
    ],
)
async def test_copy_flags_reject_explicit_parent_child_conflicts(payload):
    course_id = uuid4()
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(creator_id=uuid4(), organization_id=uuid4())
    version_repo.working.return_value = None
    source = _version(course_id, 1, CourseVersionStatus.PUBLISHED)
    version_repo.read_for_course.return_value = source
    with pytest.raises(ValueError, match="requires"):
        await CourseVersioningService(course_repo, version_repo, session).create_draft(
            course_id,
            CreateCourseVersionDTO.model_validate({"sourceVersionId": str(source.id), **payload}),
        )
    version_repo.create.assert_not_awaited()
    version_repo.clone_structure.assert_not_awaited()
    session.rollback.assert_awaited_once()


def test_patch_distinguishes_omitted_empty_and_null_fields():
    omitted = UpdateCourseVersionDTO.model_validate({})
    empty = UpdateCourseVersionDTO.model_validate({"tags": []})
    assert omitted.model_dump(exclude_unset=True) == {}
    assert empty.model_dump(exclude_unset=True) == {"tags": []}
    assert UpdateCourseVersionDTO.model_validate({"imageUrl": None}).model_dump(
        exclude_unset=True
    ) == {"image_url": None}
    with pytest.raises(ValidationError):
        UpdateCourseVersionDTO.model_validate({"title": None})
    with pytest.raises(ValidationError):
        UpdateCourseVersionDTO.model_validate({"version": 9})


def test_published_version_response_serializes_json_with_camel_case_and_enums():
    timestamp = datetime(2026, 12, 15, 12, 30, tzinfo=UTC)
    version = _version(uuid4(), 1, CourseVersionStatus.PUBLISHED, published_at=timestamp)

    payload = CourseVersionResponse.model_validate(version, from_attributes=True).model_dump(
        mode="json", by_alias=True
    )

    assert payload["publishedAt"] == timestamp.isoformat().replace("+00:00", "Z")
    assert payload["courseId"] == str(version.course_id)
    assert payload["status"] == "published"
    assert payload["difficulty"] == "beginner"
    assert "published_at" not in payload


def test_draft_response_serializes_null_published_at():
    version = _version(uuid4(), 1)
    payload = CourseVersionResponse.model_validate(version, from_attributes=True).model_dump(
        mode="json", by_alias=True
    )
    assert payload["publishedAt"] is None


def test_create_course_dto_rejects_system_fields():
    with pytest.raises(ValidationError):
        CreateCourseDTO.model_validate(
            {"title": "T", "description": "D", "creatorId": str(uuid4())}
        )


@pytest.mark.asyncio
async def test_empty_version_requires_both_metadata_fields_and_preserves_explicit_empty():
    course_id = uuid4()
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course = Course(creator_id=uuid4(), organization_id=uuid4(), published_version_id=uuid4())
    course_repo.lock_for_update.return_value = course
    version_repo.working.return_value = None
    service = CourseVersioningService(course_repo, version_repo, session)

    with pytest.raises(ValueError, match="Title and description"):
        await service.create_draft(course_id, CreateCourseVersionDTO(title="Only title"))
    version_repo.create.assert_not_awaited()
    session.commit.assert_not_awaited()
    assert course.published_version_id is not None

    version_repo.next_number.return_value = 2
    created = await service.create_draft(
        course_id, CreateCourseVersionDTO(title="", description="")
    )
    assert created.title == ""
    assert created.description == ""
    assert course.published_version_id is not None


@pytest.mark.parametrize(
    "status",
    [CourseVersionStatus.DRAFT, CourseVersionStatus.IN_GENERATION],
)
@pytest.mark.asyncio
async def test_create_draft_rejected_when_working_version_exists(status):
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(creator_id=uuid4(), organization_id=uuid4())
    version_repo.working.return_value = _version(uuid4(), 2, status)
    service = CourseVersioningService(course_repo, version_repo, session)

    with pytest.raises(ValueError, match="already exists"):
        await service.create_draft(uuid4(), CreateCourseVersionDTO(title="T", description="D"))

    version_repo.create.assert_not_awaited()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.parametrize("course_state", ["archived", "missing"])
@pytest.mark.asyncio
async def test_create_draft_rejected_for_archived_or_missing_course(course_state):
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = (
        None
        if course_state == "missing"
        else Course(creator_id=uuid4(), organization_id=uuid4(), archived_at=datetime.now(UTC))
    )
    service = CourseVersioningService(course_repo, version_repo, session)

    error = NotFoundError if course_state == "missing" else ValueError
    with pytest.raises(error):
        await service.create_draft(uuid4(), CreateCourseVersionDTO(title="T", description="D"))

    version_repo.create.assert_not_awaited()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.parametrize("status", list(CourseVersionStatus))
@pytest.mark.asyncio
async def test_update_draft_only_updates_draft_and_preserves_omitted_fields(status):
    course_id, version_id = uuid4(), uuid4()
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(creator_id=uuid4(), organization_id=uuid4())
    version = _version(
        course_id,
        1,
        status,
        image_url="https://image.test/old.png",
        changelog="old changelog",
        tags=["old"],
    )
    version.id = version_id
    version_repo.lock_for_update.return_value = version
    service = CourseVersioningService(course_repo, version_repo, session)
    dto = UpdateCourseVersionDTO(title="Updated", tags=[])

    if status is CourseVersionStatus.DRAFT:
        updated = await service.update_draft(course_id, version_id, dto)
        assert updated.title == "Updated"
        assert updated.tags == []
        assert updated.image_url == "https://image.test/old.png"
        assert updated.changelog == "old changelog"
        version_repo.update.assert_awaited_once_with(version)
        session.commit.assert_awaited_once()
    else:
        with pytest.raises(ValueError, match="Only draft"):
            await service.update_draft(course_id, version_id, dto)
        version_repo.update.assert_not_awaited()
        session.commit.assert_not_awaited()
        session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_update_draft_clears_nullable_fields_on_repository_object():
    course_id, version_id = uuid4(), uuid4()
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(creator_id=uuid4(), organization_id=uuid4())
    version = _version(
        course_id,
        1,
        image_url="https://image.test/old.png",
        changelog="old changelog",
    )
    version.id = version_id
    version_repo.lock_for_update.return_value = version
    service = CourseVersioningService(course_repo, version_repo, session)

    saved = await service.update_draft(
        course_id,
        version_id,
        UpdateCourseVersionDTO(image_url=None, changelog=None),
    )

    assert saved.image_url is None
    assert saved.changelog is None
    version_repo.update.assert_awaited_once_with(version)
    assert version_repo.update.await_args.args[0].image_url is None
    assert version_repo.update.await_args.args[0].changelog is None
    session.commit.assert_awaited_once()


@pytest.mark.parametrize(
    "failure", ["archived_course", "missing_course", "missing_version", "wrong_course"]
)
@pytest.mark.asyncio
async def test_update_draft_rejections_do_not_write(failure):
    course_id, version_id = uuid4(), uuid4()
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = (
        None
        if failure == "missing_course"
        else Course(
            creator_id=uuid4(),
            organization_id=uuid4(),
            archived_at=datetime.now(UTC) if failure == "archived_course" else None,
        )
    )
    version_repo.lock_for_update.return_value = (
        None if failure in {"missing_version", "wrong_course"} else _version(course_id, 1)
    )
    service = CourseVersioningService(course_repo, version_repo, session)

    expected = (
        NotFoundError
        if failure in {"missing_course", "missing_version", "wrong_course"}
        else ValueError
    )
    with pytest.raises(expected):
        await service.update_draft(course_id, version_id, UpdateCourseVersionDTO(title="change"))

    version_repo.update.assert_not_awaited()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_update_failure_rolls_back_and_can_be_retried():
    course_id, version_id = uuid4(), uuid4()
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(creator_id=uuid4(), organization_id=uuid4())
    version = _version(course_id, 1)
    version.id = version_id
    version_repo.lock_for_update.return_value = version
    version_repo.update.side_effect = [RuntimeError("write failed"), None]
    service = CourseVersioningService(course_repo, version_repo, session)
    dto = UpdateCourseVersionDTO(title="retry")

    with pytest.raises(RuntimeError, match="write failed"):
        await service.update_draft(course_id, version_id, dto)
    session.rollback.assert_awaited_once()
    session.commit.assert_not_awaited()

    await service.update_draft(course_id, version_id, dto)
    assert version.title == "retry"
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_cancelled_update_rolls_back_and_propagates_cancellation():
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.side_effect = asyncio.CancelledError
    service = CourseVersioningService(course_repo, version_repo, session)

    with pytest.raises(asyncio.CancelledError):
        await service.update_draft(uuid4(), uuid4(), UpdateCourseVersionDTO(title="x"))

    session.rollback.assert_awaited_once()
    session.commit.assert_not_awaited()


@pytest.mark.parametrize("failure_point", ["create", "commit"])
@pytest.mark.asyncio
async def test_empty_create_failure_rolls_back_and_retries(failure_point):
    course_id = uuid4()
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(creator_id=uuid4(), organization_id=uuid4())
    version_repo.working.return_value = None
    version_repo.next_number.return_value = 3
    if failure_point == "create":
        version_repo.create.side_effect = [RuntimeError("create failed"), None]
    else:
        session.commit.side_effect = [RuntimeError("commit failed"), None]
    service = CourseVersioningService(course_repo, version_repo, session)
    dto = CreateCourseVersionDTO(title="T", description="D")

    with pytest.raises(RuntimeError):
        await service.create_draft(course_id, dto)
    session.rollback.assert_awaited_once()
    await service.create_draft(course_id, dto)
    assert version_repo.create.await_count == 2
    assert session.commit.await_count == (1 if failure_point == "create" else 2)


@pytest.mark.asyncio
async def test_create_draft_cancellation_before_commit_rolls_back():
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(creator_id=uuid4(), organization_id=uuid4())
    version_repo.working.return_value = None
    version_repo.next_number.side_effect = asyncio.CancelledError
    service = CourseVersioningService(course_repo, version_repo, session)

    with pytest.raises(asyncio.CancelledError):
        await service.create_draft(uuid4(), CreateCourseVersionDTO(title="T", description="D"))

    version_repo.create.assert_not_awaited()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.parametrize("override", [None, []])
@pytest.mark.asyncio
async def test_copy_from_published_inherits_or_overrides_learning_objectives(override):
    course_id = uuid4()
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    source = _version(course_id, 1, CourseVersionStatus.PUBLISHED)
    source.learning_objectives = ["source objective"]
    source.course_settings = {
        "navigation_policy": "free",
        "completion_policy": "all_lessons",
        "mentor_enabled": True,
    }
    source.assignment_settings = {"practice_enabled": True, "tests_enabled": True, "pool_size": 1}
    course = Course(creator_id=uuid4(), organization_id=uuid4(), published_version_id=source.id)
    course_repo.lock_for_update.return_value = course
    version_repo.working.return_value = None
    version_repo.read_for_course.return_value = source
    version_repo.next_number.return_value = 2
    service = CourseVersioningService(course_repo, version_repo, session)
    payload = {"sourceVersionId": str(source.id)}
    if override is not None:
        payload["learningObjectives"] = override

    target = await service.create_draft(course_id, CreateCourseVersionDTO.model_validate(payload))

    assert target.learning_objectives == (
        override if override is not None else source.learning_objectives
    )
    version_repo.clone_structure.assert_awaited_once_with(
        source.id,
        target.id,
        copy_modules=True,
        copy_lessons=True,
        copy_content=True,
        copy_assignments=True,
    )
    assert source.learning_objectives == ["source objective"]
    assert target.course_settings is not source.course_settings
    assert target.assignment_settings is not source.assignment_settings
    target.course_settings["mentor_enabled"] = False
    assert source.course_settings["mentor_enabled"] is True
    assert course.published_version_id == source.id


@pytest.mark.parametrize(
    ("settings_field", "settings_value"),
    [
        ("course_settings", {}),
        ("course_settings", {"mentorEnabled": False}),
        ("assignment_settings", {}),
        ("assignment_settings", {"poolSize": 0}),
    ],
)
@pytest.mark.parametrize("copy_settings", [None, True, False])
@pytest.mark.asyncio
async def test_copy_from_source_rejects_explicit_settings_before_any_write(
    settings_field, copy_settings, settings_value
):
    course_id = uuid4()
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(creator_id=uuid4(), organization_id=uuid4())
    payload = {"sourceVersionId": str(uuid4()), settings_field: settings_value}
    if copy_settings is not None:
        payload["copySettings"] = copy_settings
    service = CourseVersioningService(course_repo, version_repo, session)

    with pytest.raises(ValueError, match="Settings cannot be supplied"):
        await service.create_draft(course_id, CreateCourseVersionDTO.model_validate(payload))

    version_repo.read_for_course.assert_not_awaited()
    version_repo.create.assert_not_awaited()
    version_repo.clone_structure.assert_not_awaited()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.parametrize("copy_settings", [None, True, False])
@pytest.mark.asyncio
async def test_copy_settings_source_or_defaults_by_copy_settings_flag(copy_settings):
    course_id = uuid4()
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    source = _version(course_id, 1, CourseVersionStatus.PUBLISHED)
    source.course_settings = {
        "navigation_policy": "sequential",
        "completion_policy": "all_lessons",
        "mentor_enabled": False,
    }
    source.assignment_settings = {
        "creation_policy": "teacher_only",
        "evaluation_policy": "hybrid",
        "auto_generate_missing": True,
        "practice_enabled": False,
        "tests_enabled": False,
        "pool_size": 7,
    }
    course_repo.lock_for_update.return_value = Course(creator_id=uuid4(), organization_id=uuid4())
    version_repo.read_for_course.return_value = source
    version_repo.working.return_value = None
    version_repo.next_number.return_value = 2
    payload = {"sourceVersionId": str(source.id)}
    if copy_settings is not None:
        payload["copySettings"] = copy_settings

    result = await CourseVersioningService(course_repo, version_repo, session).create_draft(
        course_id, CreateCourseVersionDTO.model_validate(payload)
    )

    if copy_settings is False:
        assert result.course_settings == {
            "navigation_policy": "free",
            "completion_policy": "all_lessons",
            "mentor_enabled": True,
        }
        assert result.assignment_settings["pool_size"] == 1
    else:
        assert result.course_settings == source.course_settings
        assert result.assignment_settings == source.assignment_settings
        assert result.course_settings is not source.course_settings
        assert result.assignment_settings is not source.assignment_settings
    assert course_repo.lock_for_update.return_value.published_version_id is None
    session.commit.assert_awaited_once()


def test_settings_dtos_reject_null_unknown_and_wrong_owner_fields():
    for payload in ({"visibility": None}, {"unknown": True}):
        with pytest.raises(ValidationError):
            CourseAvailabilityUpdateDTO.model_validate(payload)
    for model, payload in (
        (CourseSettingsDTO, {"visibility": "public"}),
        (AssignmentSettingsDTO, {"poolSize": -1}),
        (CourseSettingsUpdateDTO, {"navigationPolicy": None}),
        (AssignmentSettingsUpdateDTO, {"practiceEnabled": 1}),
        (AssignmentSettingsUpdateDTO, {"notASetting": True}),
    ):
        with pytest.raises(ValidationError):
            model.model_validate(payload)
    assert AssignmentSettingsUpdateDTO.model_validate(
        {"poolSize": 0, "practiceEnabled": False}
    ).model_dump(exclude_unset=True) == {"practice_enabled": False, "pool_size": 0}


def test_create_paths_fill_settings_defaults_when_a_valid_partial_map_is_supplied():
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    service = CourseVersioningService(course_repo, version_repo, session)
    _, created = asyncio.run(
        service.create_course(
            CreateCourseVersionDTO(
                title="T",
                description="D",
                course_settings={"mentorEnabled": False},
                assignment_settings={"poolSize": 0},
            ),
            uuid4(),
            uuid4(),
        )
    )
    assert created.course_settings == {
        "navigation_policy": "free",
        "completion_policy": "all_lessons",
        "mentor_enabled": False,
    }
    assert created.assignment_settings["pool_size"] == 0
    assert created.assignment_settings["practice_enabled"] is True


def test_version_dtos_validate_nested_settings_on_every_write_path():
    with pytest.raises(ValidationError):
        UpdateCourseVersionDTO.model_validate(
            {"title": "valid", "courseSettings": {"visibility": "public"}}
        )
    with pytest.raises(ValidationError):
        UpdateCourseVersionDTO.model_validate({"assignmentSettings": {"poolSize": -1}})
    with pytest.raises(ValidationError):
        CreateCourseVersionDTO.model_validate(
            {"title": "t", "description": "d", "assignmentSettings": {"bad": 1}}
        )


@pytest.mark.asyncio
async def test_settings_patch_merges_after_locks_and_preserves_other_keys():
    course_id, version_id = uuid4(), uuid4()
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(creator_id=uuid4(), organization_id=uuid4())
    version = _version(
        course_id,
        2,
        course_settings={
            "navigation_policy": "sequential",
            "completion_policy": "all_lessons",
            "mentor_enabled": True,
        },
        assignment_settings={
            "creation_policy": "teacher_only",
            "evaluation_policy": "teacher_only",
            "auto_generate_missing": False,
            "practice_enabled": True,
            "tests_enabled": True,
            "pool_size": 3,
        },
    )
    version.id = version_id
    version_repo.lock_for_update.return_value = version
    service = CourseVersioningService(course_repo, version_repo, session)

    updated = await service.update_draft(
        course_id,
        version_id,
        UpdateCourseVersionDTO(
            title="renamed",
            course_settings={"mentorEnabled": False},
            assignment_settings={"poolSize": 0, "practiceEnabled": False},
        ),
    )

    assert updated.title == "renamed"
    assert updated.course_settings == {
        "navigation_policy": "sequential",
        "completion_policy": "all_lessons",
        "mentor_enabled": False,
    }
    assert updated.assignment_settings["pool_size"] == 0
    assert updated.assignment_settings["practice_enabled"] is False
    assert updated.assignment_settings["tests_enabled"] is True
    version_repo.lock_for_update.assert_awaited_once_with(course_id, version_id)
    version_repo.update.assert_awaited_once_with(updated)
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_settings_patch_order_is_course_lock_version_lock_merge_update_commit():
    course_id, version_id = uuid4(), uuid4()
    order = []
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course = Course(creator_id=uuid4(), organization_id=uuid4())
    version = _version(
        course_id,
        1,
        course_settings={
            "navigation_policy": "free",
            "completion_policy": "all_lessons",
            "mentor_enabled": True,
        },
    )
    version.id = version_id

    async def lock_course(_course_id):
        order.append("course_lock")
        return course

    async def lock_version(_course_id, _version_id):
        order.append("version_lock")
        return version

    async def update_version(changed):
        order.append("update")
        assert changed.course_settings["navigation_policy"] == "sequential"

    async def commit():
        order.append("commit")

    course_repo.lock_for_update.side_effect = lock_course
    version_repo.lock_for_update.side_effect = lock_version
    version_repo.update.side_effect = update_version
    session.commit.side_effect = commit

    await CourseVersioningService(course_repo, version_repo, session).update_draft(
        course_id,
        version_id,
        UpdateCourseVersionDTO(course_settings={"navigationPolicy": "sequential"}),
    )

    assert order == ["course_lock", "version_lock", "update", "commit"]
    version_repo.read_for_course.assert_not_awaited()


@pytest.mark.asyncio
async def test_settings_patch_rolls_back_if_settings_persistence_fails():
    course_id, version_id = uuid4(), uuid4()
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(creator_id=uuid4(), organization_id=uuid4())
    version = _version(
        course_id,
        1,
        course_settings={
            "navigation_policy": "free",
            "completion_policy": "all_lessons",
            "mentor_enabled": True,
        },
    )
    version.id = version_id
    version_repo.lock_for_update.return_value = version
    version_repo.update.side_effect = RuntimeError("settings persistence failed")

    with pytest.raises(RuntimeError, match="settings persistence failed"):
        await CourseVersioningService(course_repo, version_repo, session).update_draft(
            course_id,
            version_id,
            UpdateCourseVersionDTO(course_settings={"mentorEnabled": False}),
        )

    version_repo.update.assert_awaited_once_with(version)
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_delete_draft_locks_course_then_version_and_commits():
    course_id = uuid4()
    version = _version(course_id, 3)
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(creator_id=uuid4(), organization_id=uuid4())
    version_repo.active_count.return_value = 3
    version_repo.lock_for_update.return_value = version

    await CourseVersioningService(course_repo, version_repo, session).delete_draft(
        course_id, version.id
    )

    course_repo.lock_for_update.assert_awaited_once_with(course_id)
    version_repo.lock_for_update.assert_awaited_once_with(course_id, version.id)
    version_repo.delete_draft.assert_awaited_once_with(version.id)
    session.commit.assert_awaited_once()
    session.rollback.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_draft_failure_rolls_back_without_commit():
    course_id = uuid4()
    version = _version(course_id, 3)
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(creator_id=uuid4(), organization_id=uuid4())
    version_repo.active_count.return_value = 3
    version_repo.lock_for_update.return_value = version
    version_repo.delete_draft.side_effect = ValueError("learning results")

    with pytest.raises(ValueError, match="learning results"):
        await CourseVersioningService(course_repo, version_repo, session).delete_draft(
            course_id, version.id
        )

    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.parametrize(
    ("other_versions", "status", "message"),
    [
        (1, CourseVersionStatus.DRAFT, "only active"),
        (2, CourseVersionStatus.PUBLISHED, "Only draft"),
        (2, CourseVersionStatus.ARCHIVED, "Only draft"),
    ],
)
@pytest.mark.asyncio
async def test_delete_draft_refuses_single_version_and_non_draft_state(
    other_versions, status, message
):
    course_id = uuid4()
    version = _version(course_id, 3, status)
    course_repo, version_repo, session = AsyncMock(), AsyncMock(), AsyncMock()
    course_repo.lock_for_update.return_value = Course(creator_id=uuid4(), organization_id=uuid4())
    version_repo.active_count.return_value = other_versions
    version_repo.lock_for_update.return_value = version

    with pytest.raises(ValueError, match=message):
        await CourseVersioningService(course_repo, version_repo, session).delete_draft(
            course_id, version.id
        )

    version_repo.delete_draft.assert_not_awaited()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()
