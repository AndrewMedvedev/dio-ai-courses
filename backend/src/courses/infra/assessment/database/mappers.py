# pyright: reportArgumentType=false, reportAttributeAccessIssue=false

from ddf.infra.database.sqlalchemy.data_mapper import DataMapper

from src.courses.domain.assessment.entities import (
    Assignment,
    AssignmentAttempt,
    AssignmentEvaluation,
    AssignmentVersion,
)
from src.courses.domain.assessment.enums import (
    AssignmentSource,
    AssignmentStatus,
    AssignmentType,
    AttemptStatus,
    EvaluationResult,
    EvaluationStatus,
    ExaminerType,
    UnitType,
)

from .models import (
    AssignmentAttemptOrm,
    AssignmentEvaluationOrm,
    AssignmentOrm,
    AssignmentVersionOrm,
)


class AssignmentMapper(DataMapper[Assignment, AssignmentOrm]):
    @staticmethod
    def from_model(model: AssignmentOrm) -> Assignment:
        return Assignment(
            id=model.id,
            created_at=model.created_at,
            updated_at=model.updated_at,
            deleted_at=model.deleted_at,
            course_version_id=model.course_version_id,
            type=AssignmentType(model.type),
            source=AssignmentSource(model.source),
            status=AssignmentStatus(model.status),
            unit_type=UnitType(model.unit_type),
            unit_id=model.unit_id,
        )

    @staticmethod
    def to_model(entity: Assignment) -> AssignmentOrm:
        return AssignmentOrm(
            id=entity.id,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            deleted_at=entity.deleted_at,
            course_version_id=entity.course_version_id,
            type=entity.type.value,
            source=entity.source.value,
            status=entity.status.value,
            unit_type=entity.unit_type.value,
            unit_id=entity.unit_id,
        )


class AssignmentVersionMapper(DataMapper[AssignmentVersion, AssignmentVersionOrm]):
    @staticmethod
    def from_model(model: AssignmentVersionOrm) -> AssignmentVersion:
        return AssignmentVersion(
            id=model.id,
            created_at=model.created_at,
            updated_at=model.updated_at,
            deleted_at=model.deleted_at,
            assignment_id=model.assignment_id,
            version=model.version,
            title=model.title,
            description=model.description,
            content=model.content,
            rules=model.rules,
        )

    @staticmethod
    def to_model(entity: AssignmentVersion) -> AssignmentVersionOrm:
        return AssignmentVersionOrm(
            id=entity.id,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            deleted_at=entity.deleted_at,
            assignment_id=entity.assignment_id,
            version=entity.version,
            title=entity.title,
            description=entity.description,
            content=entity.content,
            rules=entity.rules,
        )


class AssignmentAttemptMapper(DataMapper[AssignmentAttempt, AssignmentAttemptOrm]):
    @staticmethod
    def from_model(model: AssignmentAttemptOrm) -> AssignmentAttempt:
        return AssignmentAttempt(
            id=model.id,
            created_at=model.created_at,
            updated_at=model.updated_at,
            deleted_at=model.deleted_at,
            assignment_id=model.assignment_id,
            version_id=model.version_id,
            member_id=model.member_id,
            attempt=model.attempt,
            status=AttemptStatus(model.status),
            answers=model.answers,
            expires_at=model.expires_at,
        )

    @staticmethod
    def to_model(entity: AssignmentAttempt) -> AssignmentAttemptOrm:
        return AssignmentAttemptOrm(
            id=entity.id,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            deleted_at=entity.deleted_at,
            assignment_id=entity.assignment_id,
            version_id=entity.version_id,
            member_id=entity.member_id,
            attempt=entity.attempt,
            status=entity.status.value,
            answers=entity.answers,
            expires_at=entity.expires_at,
        )


class AssignmentEvaluationMapper(DataMapper[AssignmentEvaluation, AssignmentEvaluationOrm]):
    @staticmethod
    def from_model(model: AssignmentEvaluationOrm) -> AssignmentEvaluation:
        return AssignmentEvaluation(
            id=model.id,
            created_at=model.created_at,
            updated_at=model.updated_at,
            deleted_at=model.deleted_at,
            attempt_id=model.attempt_id,
            examiner_type=ExaminerType(model.examiner_type),
            examiner_id=model.examiner_id,
            status=EvaluationStatus(model.status),
            result=EvaluationResult(model.result),
            score=model.score,
            feedback=model.feedback,
            completed_at=model.completed_at,
        )

    @staticmethod
    def to_model(entity: AssignmentEvaluation) -> AssignmentEvaluationOrm:
        return AssignmentEvaluationOrm(
            id=entity.id,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            deleted_at=entity.deleted_at,
            attempt_id=entity.attempt_id,
            examiner_type=entity.examiner_type.value,
            examiner_id=entity.examiner_id,
            status=entity.status.value,
            result=entity.result.value,
            score=entity.score,
            feedback=entity.feedback,
            completed_at=entity.completed_at,
        )
