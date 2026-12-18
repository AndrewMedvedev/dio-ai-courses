from uuid import uuid4

import pytest
from pydantic import ValidationError

from src.courses.application.catalog.dtos.course import CreateCourseDTO
from src.courses.application.catalog.dtos.lesson import UpdateLessonDTO
from src.courses.application.catalog.dtos.module import UpdateModuleDTO
from src.courses.application.catalog.dtos.settings import AssignmentSettingsUpdateDTO
from src.courses.application.catalog.dtos.version import (
    CreateCourseVersionDTO,
    UpdateCourseVersionDTO,
)


@pytest.mark.parametrize("dto_type", [UpdateLessonDTO, UpdateModuleDTO])
@pytest.mark.parametrize(
    "field",
    [
        "courseId",
        "courseVersionId",
        "moduleId",
        "versionId",
        "rank",
        "deletedAt",
        "id",
    ],
)
def test_material_patch_rejects_parent_and_system_fields(dto_type, field):
    with pytest.raises(ValidationError):
        dto_type.model_validate({field: str(uuid4())})


@pytest.mark.parametrize(
    "dto_type", [CreateCourseDTO, CreateCourseVersionDTO, UpdateCourseVersionDTO]
)
def test_image_fields_reject_temporary_signed_urls(dto_type):
    with pytest.raises(ValidationError):
        dto_type.model_validate(
            {
                "title": "t",
                "description": "d",
                "imageUrl": "https://cdn.example/image.png?X-Amz-Signature=abc&X-Amz-Expires=60",
            }
        )


def test_image_fields_accept_persistent_urls_and_ids():
    assert (
        CreateCourseDTO(title="t", description="d", imageUrl="asset_123").image_url == "asset_123"
    )
    assert CreateCourseVersionDTO(
        title="t", description="d", imageUrl="https://cdn.example/image.png"
    ).image_url.endswith("image.png")


def test_pool_size_rejects_boolean_in_patch():
    with pytest.raises(ValidationError):
        AssignmentSettingsUpdateDTO.model_validate({"practiceEnabled": False, "poolSize": True})


def test_material_patch_accepts_business_fields_and_camel_case():
    expected_estimated_time = 15
    lesson = UpdateLessonDTO.model_validate(
        {
            "learningObjectives": ["objective"],
            "estimatedTimeMinutes": expected_estimated_time,
        }
    )
    module = UpdateModuleDTO.model_validate({"learningObjectives": ["objective"]})

    assert lesson.learning_objectives == ["objective"]
    assert lesson.estimated_time_minutes == expected_estimated_time
    assert module.learning_objectives == ["objective"]
