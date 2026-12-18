from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import Enum, String

from src.courses.domain.catalog.entities import Course, CourseVersion
from src.courses.domain.catalog.enums import (
    CourseEnrollmentMode,
    CourseVersionStatus,
    CourseVisibility,
    DifficultyLevel,
)
from src.courses.infra.catalog.database.mappers import CourseMapper, CourseVersionMapper
from src.courses.infra.catalog.database.models import CourseOrm, CourseVersionOrm


def test_course_enum_values_round_trip_as_strings() -> None:
    published_version_id = uuid4()
    entity = Course(
        id=uuid4(),
        creator_id=uuid4(),
        organization_id=uuid4(),
        published_version_id=published_version_id,
        popularity=17,
        visibility=CourseVisibility.PUBLIC,
        enrollment_mode=CourseEnrollmentMode.INVITE_ONLY,
    )

    model = CourseMapper.to_model(entity)

    assert model.visibility == CourseVisibility.PUBLIC.value
    assert model.enrollment_mode == CourseEnrollmentMode.INVITE_ONLY.value
    restored = CourseMapper.from_model(model)
    assert restored.id == entity.id
    assert restored.creator_id == entity.creator_id
    assert restored.organization_id == entity.organization_id
    assert restored.popularity == entity.popularity
    assert restored.published_version_id == published_version_id
    assert restored.visibility is CourseVisibility.PUBLIC
    assert restored.enrollment_mode is CourseEnrollmentMode.INVITE_ONLY


def test_course_version_enum_values_round_trip_as_strings() -> None:
    entity = CourseVersion(
        course_id=uuid4(),
        version=3,
        title="Version",
        description="Description",
        difficulty=DifficultyLevel.INTERMEDIATE,
        tags=["tag"],
        image_url="image-id",
        learning_objectives=["objective"],
        course_settings={"nested": {"enabled": True}},
        assignment_settings={"pool": 3},
        changelog="change",
        published_at=datetime.now(UTC),
        status=CourseVersionStatus.DRAFT,
    )

    model = CourseVersionMapper.to_model(entity)

    assert model.status == CourseVersionStatus.DRAFT.value
    assert model.difficulty == DifficultyLevel.INTERMEDIATE.value
    restored = CourseVersionMapper.from_model(model)
    assert restored.id == entity.id
    assert restored.course_id == entity.course_id
    assert restored.version == entity.version
    assert restored.status is CourseVersionStatus.DRAFT
    assert restored.difficulty is DifficultyLevel.INTERMEDIATE
    assert restored.image_url == entity.image_url
    assert restored.learning_objectives == entity.learning_objectives
    assert restored.course_settings == entity.course_settings
    assert restored.assignment_settings == entity.assignment_settings
    assert restored.changelog == entity.changelog
    assert restored.published_at == entity.published_at


def test_catalog_enum_columns_are_not_sqlalchemy_enums() -> None:
    assert isinstance(CourseOrm.__table__.c.visibility.type, String)
    assert isinstance(CourseOrm.__table__.c.enrollment_mode.type, String)
    assert isinstance(CourseVersionOrm.__table__.c.status.type, String)
    assert isinstance(CourseVersionOrm.__table__.c.difficulty.type, String)
    assert not isinstance(CourseOrm.__table__.c.visibility.type, Enum)
    assert not isinstance(CourseVersionOrm.__table__.c.status.type, Enum)


def test_mapper_read_rejects_unknown_string_enum_value() -> None:
    now = datetime.now(UTC)
    model = CourseVersionOrm(
        id=uuid4(),
        created_at=now,
        updated_at=now,
        deleted_at=None,
        course_id=uuid4(),
        version=1,
        title="Version",
        description="Description",
        difficulty="intermediate",
        tags=[],
        image_url=None,
        learning_objectives=[],
        course_settings={},
        assignment_settings={},
        status="not_a_status",
        changelog=None,
        published_at=None,
    )

    try:
        CourseVersionMapper.from_model(model)
    except ValueError:
        pass
    else:
        raise AssertionError("Unknown persisted enum value must not be silently accepted")
