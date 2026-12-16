from uuid import UUID

from ddf.application.exceptions import NotFoundError
from ddf.domain.exceptions import InvalidStateError
from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.application.catalog.dtos.lesson import CopyLessonDTO, LessonResponse
from src.courses.application.catalog.dtos.module import CopyModuleDTO, ModuleResponse
from src.courses.application.catalog.repos import (
    CourseRepository,
    CourseVersionRepository,
    LessonRepository,
    ModuleRepository,
)
from src.courses.domain.catalog.enums import CourseVersionStatus


async def copy_module(
    course_id: UUID,
    version_id: UUID,
    dto: CopyModuleDTO,
    *,
    course_repo: CourseRepository,
    version_repo: CourseVersionRepository,
    module_repo: ModuleRepository,
    session: AsyncSession,
) -> ModuleResponse:
    try:
        source_ownership = await module_repo.read_course_ownership(dto.source_module_id)
        if source_ownership is None:
            raise NotFoundError("Source module not found")
        if source_ownership[0] != course_id:
            raise NotFoundError("Source module does not belong to this course")

        course = await course_repo.lock_for_update(course_id)
        if course is None or course.is_archived:
            raise NotFoundError("Active course not found")
        target = await version_repo.lock_for_update(course_id, version_id)
        if target is None:
            raise NotFoundError("Target course version not found")
        if target.status is not CourseVersionStatus.DRAFT:
            raise InvalidStateError("Modules can only be copied into a draft program")

        source_version_id = source_ownership[2]
        if source_version_id is None:
            raise NotFoundError("Source module has no course version")
        source = await version_repo.read_for_course(course_id, source_version_id)
        if source is None or (
            source.status not in {CourseVersionStatus.PUBLISHED, CourseVersionStatus.ARCHIVED}
            and not (source.status is CourseVersionStatus.DRAFT and source.id == target.id)
        ):
            raise InvalidStateError("Source version cannot be copied")
        if not dto.copy_lessons and dto.copy_content and "copy_content" in dto.model_fields_set:
            raise ValueError("copy_content requires copy_lessons")
        if source_ownership != await module_repo.read_course_ownership(dto.source_module_id):
            raise NotFoundError("Source module ownership changed")

        copied = await module_repo.copy_to_draft(
            dto.source_module_id,
            version_id,
            dto=dto,
            copy_content=dto.copy_content and dto.copy_lessons,
            copy_assignments=dto.copy_assignments,
        )
        response = ModuleResponse.model_validate(copied, from_attributes=True)
        await session.commit()
        return response
    except BaseException:
        await session.rollback()
        raise


async def copy_lesson(
    course_id: UUID,
    version_id: UUID,
    dto: CopyLessonDTO,
    *,
    course_repo: CourseRepository,
    version_repo: CourseVersionRepository,
    lesson_repo: LessonRepository,
    module_repo: ModuleRepository,
    session: AsyncSession,
) -> LessonResponse:
    try:
        source_ownership = await lesson_repo.read_course_ownership(dto.source_lesson_id)
        target_ownership = await module_repo.read_course_ownership(dto.target_module_id)
        if source_ownership is None:
            raise NotFoundError("Source lesson not found")
        if target_ownership is None:
            raise NotFoundError("Target module not found")
        if target_ownership[0] != course_id or target_ownership[2] != version_id:
            raise NotFoundError("Target module does not belong to this course version")
        if source_ownership[0] != course_id:
            raise NotFoundError("Source lesson does not belong to this course")

        course = await course_repo.lock_for_update(course_id)
        if course is None or course.is_archived:
            raise NotFoundError("Active course not found")
        target = await version_repo.lock_for_update(course_id, version_id)
        if target is None:
            raise NotFoundError("Target course version not found")
        if target.status is not CourseVersionStatus.DRAFT:
            raise InvalidStateError("Lessons can only be copied into a draft program")

        source_version_id = source_ownership[2]
        if source_version_id is None:
            raise NotFoundError("Source lesson has no course version")
        source = await version_repo.read_for_course(course_id, source_version_id)
        if source is None or (
            source.status
            not in {
                CourseVersionStatus.PUBLISHED,
                CourseVersionStatus.ARCHIVED,
            }
            and not (source.status is CourseVersionStatus.DRAFT and source.id == target.id)
        ):
            raise InvalidStateError("Source version cannot be copied")

        if source_ownership != await lesson_repo.read_course_ownership(dto.source_lesson_id):
            raise NotFoundError("Source lesson ownership changed")
        if target_ownership != await module_repo.read_course_ownership(dto.target_module_id):
            raise NotFoundError("Target module ownership changed")

        copied = await lesson_repo.copy_to_draft(
            dto.source_lesson_id,
            dto.target_module_id,
            version_id,
            position=dto.position,
            copy_content=dto.copy_content,
            copy_assignments=dto.copy_assignments,
        )
        response = LessonResponse.model_validate(copied, from_attributes=True)
        await session.commit()
        return response
    except BaseException:
        await session.rollback()
        raise
