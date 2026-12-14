# pyright: reportArgumentType=false, reportAttributeAccessIssue=false


from ddf.infra.database.sqlalchemy.data_mapper import DataMapper

from src.courses.domain.learning.entities import (
    CourseProgress,
    LessonProgress,
    LessonTheorySession,
    ModuleProgress,
)

from .models import CourseProgressOrm, LessonProgressOrm, LessonTheorySessionOrm, ModuleProgressOrm


class LessonTheorySessionMapper(DataMapper[LessonTheorySession, LessonTheorySessionOrm]):
    @staticmethod
    def from_model(model: LessonTheorySessionOrm) -> LessonTheorySession:
        return LessonTheorySession(
            id=model.id,
            created_at=model.created_at,
            updated_at=model.updated_at,
            lesson_id=model.lesson_id,
            member_id=model.member_id,
            completed_at=model.completed_at,
            active_time_seconds=model.active_time_seconds,
            max_scroll_depth_percent=model.max_scroll_depth_percent,
        )

    @staticmethod
    def to_model(entity: LessonTheorySession) -> LessonTheorySessionOrm:
        return LessonTheorySessionOrm(
            id=entity.id,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            lesson_id=entity.lesson_id,
            member_id=entity.member_id,
            completed_at=entity.completed_at,
            active_time_seconds=entity.active_time_seconds,
            max_scroll_depth_percent=entity.max_scroll_depth_percent,
        )


class LessonProgressMapper(DataMapper[LessonProgress, LessonProgressOrm]):
    @staticmethod
    def from_model(model: LessonProgressOrm) -> LessonProgress:
        return LessonProgress(
            id=model.id,
            created_at=model.created_at,
            updated_at=model.updated_at,
            module_progress_id=model.module_progress_id,
            lesson_id=model.lesson_id,
            theory_completed_at=model.theory_completed_at,
            practice_completed_at=model.practice_completed_at,
            test_completed_at=model.test_completed_at,
        )

    @staticmethod
    def to_model(entity: LessonProgress) -> LessonProgressOrm:
        return LessonProgressOrm(
            id=entity.id,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            module_progress_id=entity.module_progress_id,
            lesson_id=entity.lesson_id,
            theory_completed_at=entity.theory_completed_at,
            practice_completed_at=entity.practice_completed_at,
            test_completed_at=entity.test_completed_at,
        )


class ModuleProgressMapper(DataMapper[ModuleProgress, ModuleProgressOrm]):
    @staticmethod
    def from_model(model: ModuleProgressOrm) -> ModuleProgress:
        return ModuleProgress(
            id=model.id,
            created_at=model.created_at,
            updated_at=model.updated_at,
            course_progress_id=model.course_progress_id,
            module_id=model.module_id,
        )

    @staticmethod
    def to_model(entity: ModuleProgress) -> ModuleProgressOrm:
        return ModuleProgressOrm(
            id=entity.id,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            course_progress_id=entity.course_progress_id,
            module_id=entity.module_id,
        )


class CourseProgressMapper(DataMapper[CourseProgress, CourseProgressOrm]):
    @staticmethod
    def from_model(model: CourseProgressOrm) -> CourseProgress:
        return CourseProgress(
            id=model.id,
            created_at=model.created_at,
            updated_at=model.updated_at,
            member_id=model.member_id,
            course_id=model.course_id,
            progress_percent=model.progress_percent,
        )

    @staticmethod
    def to_model(entity: CourseProgress) -> CourseProgressOrm:
        return CourseProgressOrm(
            id=entity.id,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            member_id=entity.member_id,
            course_id=entity.course_id,
            progress_percent=entity.progress_percent,
        )
