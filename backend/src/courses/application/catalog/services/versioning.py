from copy import deepcopy
from datetime import UTC, datetime
from uuid import UUID

from ddf.application.exceptions import NotFoundError
from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.application.catalog.dtos.image_url import reject_temporary_signed_image_url
from src.courses.application.catalog.dtos.settings import (
    AssignmentSettingsDTO,
    AssignmentSettingsUpdateDTO,
    CourseSettingsDTO,
    CourseSettingsUpdateDTO,
)
from src.courses.application.catalog.dtos.version import (
    CreateCourseVersionDTO,
    UpdateCourseVersionDTO,
)
from src.courses.application.catalog.enums import CourseCompletionPolicy
from src.courses.application.catalog.repos.course import CourseRepository
from src.courses.application.catalog.repos.version import CourseVersionRepository
from src.courses.domain.catalog.entities import Course, CourseVersion
from src.courses.domain.catalog.enums import (
    CourseEnrollmentMode,
    CourseVersionStatus,
    CourseVisibility,
    DifficultyLevel,
)


class CourseVersioningService:
    def __init__(
        self,
        course_repo: CourseRepository,
        version_repo: CourseVersionRepository,
        session: AsyncSession,
    ):
        self.course_repo = course_repo
        self.version_repo = version_repo
        self.session = session

    async def create_course(
        self, dto: CreateCourseVersionDTO, creator_id: UUID, organization_id: UUID
    ) -> tuple[Course, CourseVersion]:
        try:
            if dto.title is None or dto.description is None:
                raise ValueError("Title and description are required to create a course")
            course = Course(
                creator_id=creator_id,
                organization_id=organization_id,
                visibility=CourseVisibility.PRIVATE,
                enrollment_mode=CourseEnrollmentMode.OPEN,
            )
            version = CourseVersion(
                course_id=course.id,
                version=1,
                title=dto.title,
                description=dto.description,
                difficulty=dto.difficulty or DifficultyLevel.BEGINNER,
                tags=list(dto.tags or []),
                image_url=dto.image_url,
                learning_objectives=list(dto.learning_objectives),
                course_settings=(
                    CourseSettingsDTO.model_validate(dto.course_settings).model_dump(mode="json")
                ),
                assignment_settings=(
                    AssignmentSettingsDTO.model_validate(dto.assignment_settings).model_dump(
                        mode="json"
                    )
                ),
                changelog=dto.changelog,
                status=CourseVersionStatus.DRAFT,
            )
            await self.course_repo.create(course)
            await self.version_repo.create(version)
            await self.session.commit()
            return course, version
        except BaseException:
            await self.session.rollback()
            raise

    async def create_draft(self, course_id: UUID, dto: CreateCourseVersionDTO) -> CourseVersion:
        try:
            course = await self.course_repo.lock_for_update(course_id)
            if course is None:
                raise NotFoundError(f"Course {course_id} not found")
            if course.is_archived:
                raise ValueError("An archived course cannot receive a new version")
            source = None
            copy_fields = {
                "copy_modules",
                "copy_lessons",
                "copy_content",
                "copy_assignments",
                "copy_settings",
            }
            if dto.source_version_id is None and dto.model_fields_set & copy_fields:
                raise ValueError("Copy options require a source version")
            copy_modules = dto.copy_modules
            copy_lessons = dto.copy_lessons and copy_modules
            if dto.source_version_id is not None:
                if (
                    not copy_modules
                    and dto.copy_lessons
                    and "copy_lessons" in dto.model_fields_set
                ):
                    raise ValueError("copy_lessons requires copy_modules")
                if (
                    not copy_lessons
                    and dto.copy_content
                    and "copy_content" in dto.model_fields_set
                ):
                    raise ValueError("copy_content requires copy_lessons")
                settings_fields = {"course_settings", "assignment_settings"}
                if dto.model_fields_set & settings_fields:
                    raise ValueError(
                        "Settings cannot be supplied when copying a course version; "
                        "use the settings PATCH after creation"
                    )
                source = await self.version_repo.read_for_course(course_id, dto.source_version_id)
                if source is None or source.status not in {
                    CourseVersionStatus.PUBLISHED,
                    CourseVersionStatus.ARCHIVED,
                }:
                    raise ValueError(
                        "Only published or archived versions of this course can be copied"
                    )
            if await self.version_repo.working(course_id, lock=True) is not None:
                raise ValueError("A draft or generation version already exists for this course")
            title = dto.title
            description = dto.description
            if source is None:
                if title is None or description is None:
                    raise ValueError(
                        "Title and description are required for an empty course version"
                    )
            else:
                if "title" not in dto.model_fields_set:
                    title = source.title
                if "description" not in dto.model_fields_set:
                    description = source.description
            if title is None or description is None:
                raise ValueError("Title and description cannot be null")
            image_url = (
                dto.image_url
                if "image_url" in dto.model_fields_set
                else (source.image_url if source is not None else None)
            )
            reject_temporary_signed_image_url(image_url)
            version = CourseVersion(
                course_id=course_id,
                version=await self.version_repo.next_number(course_id),
                title=title,
                description=description,
                difficulty=dto.difficulty
                or (source.difficulty if source else DifficultyLevel.BEGINNER),
                tags=list(dto.tags if dto.tags is not None else (source.tags if source else [])),
                image_url=image_url,
                learning_objectives=list(
                    dto.learning_objectives
                    if "learning_objectives" in dto.model_fields_set
                    else (source.learning_objectives if source else [])
                ),
                course_settings=(
                    deepcopy(source.course_settings)
                    if source is not None and dto.copy_settings
                    else CourseSettingsDTO.model_validate(dto.course_settings).model_dump(
                        mode="json"
                    )
                ),
                assignment_settings=(
                    deepcopy(source.assignment_settings)
                    if source is not None and dto.copy_settings
                    else (
                        AssignmentSettingsDTO.model_validate(dto.assignment_settings).model_dump(
                            mode="json"
                        )
                    )
                ),
                changelog=dto.changelog,
                status=CourseVersionStatus.DRAFT,
            )
            await self.version_repo.create(version)
            if source is not None:
                copy_content = dto.copy_content and copy_lessons
                await self.version_repo.clone_structure(
                    source.id,
                    version.id,
                    copy_modules=copy_modules,
                    copy_lessons=copy_lessons,
                    copy_content=copy_content,
                    copy_assignments=dto.copy_assignments,
                )
            await self.session.commit()
            return version
        except BaseException:
            await self.session.rollback()
            raise

    async def update_draft(
        self, course_id: UUID, version_id: UUID, dto: UpdateCourseVersionDTO
    ) -> CourseVersion:
        try:
            course = await self.course_repo.lock_for_update(course_id)
            if course is None:
                raise NotFoundError(f"Course {course_id} not found")
            if course.is_archived:
                raise ValueError("An archived course cannot be edited")
            version = await self.version_repo.lock_for_update(course_id, version_id)
            if version is None:
                raise NotFoundError(f"Course version {version_id} not found")
            if version.status is not CourseVersionStatus.DRAFT:
                raise ValueError("Only draft course versions can be edited")
            changes = dto.model_dump(exclude_unset=True)
            if "course_settings" in changes:
                current = CourseSettingsDTO.model_validate(version.course_settings)
                patch = CourseSettingsUpdateDTO.model_validate(changes["course_settings"])
                changes["course_settings"] = current.model_dump(mode="json") | patch.model_dump(
                    mode="json", exclude_unset=True
                )
            if "assignment_settings" in changes:
                current = AssignmentSettingsDTO.model_validate(version.assignment_settings)
                patch = AssignmentSettingsUpdateDTO.model_validate(changes["assignment_settings"])
                changes["assignment_settings"] = current.model_dump(
                    mode="json"
                ) | patch.model_dump(mode="json", exclude_unset=True)
            version.edit(**changes)
            await self.version_repo.update(version)
            await self.session.commit()
            return version
        except BaseException:
            await self.session.rollback()
            raise

    async def delete_draft(self, course_id: UUID, version_id: UUID) -> None:
        try:
            course = await self.course_repo.lock_for_update(course_id)
            if course is None:
                raise NotFoundError(f"Course {course_id} not found")
            if course.is_archived:
                raise ValueError("An archived course cannot be edited")
            if await self.version_repo.active_count(course_id) <= 1:
                raise ValueError("The only active course version cannot be deleted")
            version = await self.version_repo.lock_for_update(course_id, version_id)
            if version is None:
                raise NotFoundError(f"Course version {version_id} not found")
            if version.status is not CourseVersionStatus.DRAFT:
                raise ValueError("Only draft course versions can be deleted")
            await self.version_repo.delete_draft(version_id)
            await self.session.commit()
        except BaseException:
            await self.session.rollback()
            raise

    async def publish(self, course_id: UUID, version_id: UUID) -> CourseVersion:
        try:
            course = await self.course_repo.lock_for_update(course_id)
            if course is None:
                raise NotFoundError(f"Course {course_id} not found")
            if course.is_archived:
                raise ValueError("An archived course cannot be published")
            target = await self.version_repo.lock_for_update(course_id, version_id)
            if target is None:
                raise NotFoundError(f"Course version {version_id} not found")
            if target.status is CourseVersionStatus.PUBLISHED:
                if course.published_version_id == target.id:
                    await self.session.rollback()
                    return target
                raise ValueError("Published course version is not the current version")
            if target.status is not CourseVersionStatus.DRAFT:
                raise ValueError("Only a draft course version can be published")
            policy = target.course_settings.get(
                "completion_policy", CourseCompletionPolicy.ALL_LESSONS.value
            )
            if policy != CourseCompletionPolicy.ALL_LESSONS.value:
                raise ValueError(f"Unsupported completion policy: {policy}")
            assignment_settings = AssignmentSettingsDTO.model_validate(target.assignment_settings)
            readiness = await self.version_repo.publish_readiness(
                version_id,
                practice_enabled=assignment_settings.practice_enabled,
                tests_enabled=assignment_settings.tests_enabled,
            )
            if readiness["modules"] == 0 or readiness["lessons"] == 0:
                raise ValueError("A publishable program must contain modules and lessons")
            if readiness["empty_modules"]:
                raise ValueError("Every active module must contain at least one lesson")
            if readiness["draft_assignments"]:
                raise ValueError("A program with draft assignments cannot be published")

            if readiness["missing_practice"]:
                raise ValueError("Every lesson must have a published practice assignment")
            if readiness["missing_tests"]:
                raise ValueError("Every lesson must have a published test assignment")
            if readiness["invalid_assignments"]:
                raise ValueError("Assignments must reference an active unit in this version")

            previous = await self.version_repo.published(course_id)
            if previous is not None:
                previous.change_status(CourseVersionStatus.ARCHIVED)
                await self.version_repo.update(previous)
                await self.session.flush()

            target.change_status(CourseVersionStatus.PUBLISHED)
            target.published_at = datetime.now(UTC)
            course.published_version_id = target.id
            await self.version_repo.update(target)
            await self.course_repo.update(course)
            await self.session.commit()
            return target
        except BaseException:
            await self.session.rollback()
            raise
