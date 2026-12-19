# pyright: reportArgumentType=false, reportAttributeAccessIssue=false

from ddf.infra.database.sqlalchemy.data_mapper import DataMapper

from src.courses.application.catalog.dtos.basic import (
    BasicInfoDTO,
    CourseVersionBasicInfoDTO,
    LessonBasicInfoDTO,
    ModuleBasicInfoDTO,
)
from src.courses.application.catalog.dtos.settings import AssignmentSettingsDTO, CourseSettingsDTO
from src.courses.domain.catalog.entities import Course, CourseVersion, Lesson, Module
from src.courses.domain.catalog.enums import (
    CourseEnrollmentMode,
    CourseVersionStatus,
    CourseVisibility,
    DifficultyLevel,
)

from .models import CourseOrm, CourseVersionOrm, LessonOrm, ModuleOrm


class LessonMapper(DataMapper[Lesson, LessonOrm]):
    @staticmethod
    def from_model(model: LessonOrm) -> Lesson:
        return Lesson(
            id=model.id,
            created_at=model.created_at,
            updated_at=model.updated_at,
            module_id=model.module_id,
            title=model.title,
            description=model.description,
            rank=model.rank,
            learning_objectives=model.learning_objectives,
            content_blocks=model.content_blocks,
            estimated_time_minutes=model.estimated_time_minutes,
        )

    @staticmethod
    def to_model(entity: Lesson) -> LessonOrm:
        return LessonOrm(
            id=entity.id,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            module_id=entity.module_id,
            title=entity.title,
            description=entity.description,
            rank=entity.rank,
            learning_objectives=entity.learning_objectives,
            content_blocks=entity.content_blocks,
            estimated_time_minutes=entity.estimated_time_minutes,
        )

    @staticmethod
    def basic_info_mapper(row: tuple) -> LessonBasicInfoDTO:
        return LessonBasicInfoDTO(
            id=row.id,
            title=row.title,
            description=row.description,
            rank=row.rank,
            learning_objectives=row.learning_objectives,
            estimated_time_minutes=row.estimated_time_minutes,
            assignment_types=row.assignment_types,
        )


class ModuleMapper(DataMapper[Module, ModuleOrm]):
    @staticmethod
    def from_model(model: ModuleOrm) -> Module:
        return Module(
            id=model.id,
            created_at=model.created_at,
            updated_at=model.updated_at,
            course_version_id=model.course_version_id,
            title=model.title,
            description=model.description,
            rank=model.rank,
            learning_objectives=model.learning_objectives,
        )

    @staticmethod
    def to_model(entity: Module) -> ModuleOrm:
        return ModuleOrm(
            id=entity.id,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            course_version_id=entity.course_version_id,
            title=entity.title,
            description=entity.description,
            rank=entity.rank,
            learning_objectives=entity.learning_objectives,
        )

    @staticmethod
    def basic_info_mapper(row: tuple, lessons: list[BasicInfoDTO]) -> ModuleBasicInfoDTO:
        return ModuleBasicInfoDTO(
            id=row.id,
            title=row.title,
            description=row.description,
            rank=row.rank,
            learning_objectives=row.learning_objectives,
            assignment_types=row.assignment_types,
            lessons=lessons,
        )


class CourseMapper(DataMapper[Course, CourseOrm]):
    @staticmethod
    def from_model(model: CourseOrm) -> Course:
        return Course(
            id=model.id,
            created_at=model.created_at,
            updated_at=model.updated_at,
            deleted_at=model.deleted_at,
            popularity=model.popularity,
            creator_id=model.creator_id,
            organization_id=model.organization_id,
            visibility=CourseVisibility(model.visibility),
            enrollment_mode=CourseEnrollmentMode(model.enrollment_mode),
            published_version_id=model.published_version_id,
        )

    @staticmethod
    def to_model(entity: Course) -> CourseOrm:
        return CourseOrm(
            id=entity.id,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            deleted_at=entity.deleted_at,
            popularity=entity.popularity,
            creator_id=entity.creator_id,
            organization_id=entity.organization_id,
            visibility=entity.visibility.value,
            enrollment_mode=entity.enrollment_mode.value,
            published_version_id=entity.published_version_id,
        )


class CourseVersionMapper(DataMapper[CourseVersion, CourseVersionOrm]):
    @staticmethod
    def from_model(model: CourseVersionOrm) -> CourseVersion:
        return CourseVersion(
            id=model.id,
            created_at=model.created_at,
            updated_at=model.updated_at,
            deleted_at=model.deleted_at,
            course_id=model.course_id,
            version=model.version,
            title=model.title,
            description=model.description,
            difficulty=DifficultyLevel(model.difficulty),
            tags=model.tags,
            image_id=model.image_id,
            learning_objectives=model.learning_objectives,
            course_settings=model.course_settings,
            assignment_settings=model.assignment_settings,
            status=CourseVersionStatus(model.status),
            changelog=model.changelog,
        )

    @staticmethod
    def to_model(entity: CourseVersion) -> CourseVersionOrm:
        return CourseVersionOrm(
            id=entity.id,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            deleted_at=entity.deleted_at,
            course_id=entity.course_id,
            version=entity.version,
            title=entity.title,
            description=entity.description,
            difficulty=entity.difficulty.value,
            tags=entity.tags,
            image_id=entity.image_id,
            learning_objectives=entity.learning_objectives,
            course_settings=entity.course_settings,
            assignment_settings=entity.assignment_settings,
            status=entity.status.value,
            changelog=entity.changelog,
        )

    @staticmethod
    def basic_info_mapper(
        row: CourseVersionOrm, assignment_types: list[str]
    ) -> CourseVersionBasicInfoDTO:
        return CourseVersionBasicInfoDTO(
            id=row.id,
            course_id=row.course_id,
            title=row.title,
            description=row.description,
            difficulty=row.difficulty,
            tags=row.tags,
            image_id=row.image_id,
            learning_objectives=row.learning_objectives,
            version=row.version,
            modules=[BasicInfoDTO.model_validate(module) for module in row.modules],
            course_settings=CourseSettingsDTO.model_validate(row.course_settings),
            assignment_settings=AssignmentSettingsDTO.model_validate(row.assignment_settings),
            assignment_types=assignment_types,
        )
