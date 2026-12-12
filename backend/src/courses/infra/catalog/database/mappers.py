# pyright: reportArgumentType=false, reportAttributeAccessIssue=false

from ddf.infra.database.sqlalchemy.data_mapper import DataMapper

from src.courses.application.catalog.dtos.basic import (
    BasicInfoDTO,
    CourseBasicInfoDTO,
    LessonBasicInfoDTO,
    ModuleBasicInfoDTO,
)
from src.courses.application.catalog.dtos.course import AssignmentSettingsDTO, CourseSettingsDTO
from src.courses.domain.catalog.entities import Course, Lesson, Module

from .models import CourseOrm, LessonOrm, ModuleOrm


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
            course_id=model.course_id,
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
            course_id=entity.course_id,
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
            title=model.title,
            description=model.description,
            difficulty=model.difficulty,
            tags=model.tags,
            status=model.status,
            version=model.version,
            popularity=model.popularity,
            creator_id=model.creator_id,
            organization_id=model.organization_id,
            image_url=model.image_url,
            learning_objectives=model.learning_objectives,
            course_settings=model.course_settings,
            assignment_settings=model.assignment_settings,
        )

    @staticmethod
    def to_model(entity: Course) -> CourseOrm:
        return CourseOrm(
            id=entity.id,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            title=entity.title,
            description=entity.description,
            difficulty=entity.difficulty,
            tags=entity.tags,
            status=entity.status,
            version=entity.version,
            popularity=entity.popularity,
            creator_id=entity.creator_id,
            organization_id=entity.organization_id,
            image_url=entity.image_url,
            learning_objectives=entity.learning_objectives,
            course_settings=entity.course_settings,
            assignment_settings=entity.assignment_settings,
        )

    @staticmethod
    def basic_info_mapper(row: tuple, modules: list[BasicInfoDTO]) -> CourseBasicInfoDTO:
        return CourseBasicInfoDTO(
            id=row.id,
            title=row.title,
            description=row.description,
            difficulty=row.difficulty,
            tags=row.tags,
            learning_objectives=row.learning_objectives,
            version=row.version,
            modules=modules,
            course_settings=CourseSettingsDTO.model_validate(row.course_settings),
            assignment_settings=AssignmentSettingsDTO.model_validate(row.assignment_settings),
            assignment_types=row.assignment_types,
        )
