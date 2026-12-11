from uuid import UUID

from ddf.infra.database.sqlalchemy.repository import SqlAlchemyRepository
from sqlalchemy import ColumnElement, and_, case, or_, select

from src.courses.application.catalog.enums import AssignmentEvaluationPolicy
from src.courses.domain.assessment.entities import Assignment
from src.courses.domain.assessment.enums import (
    AssignmentStatus,
    AssignmentType,
    AttemptStatus,
    EvaluationResult,
    EvaluationStatus,
    ExaminerType,
    UnitType,
)
from src.courses.infra.catalog.database.models import LessonOrm, ModuleOrm
from src.courses.infra.enrollment.database.models import MemberOrm

from ..mappers import (
    AssignmentMapper,
)
from ..models import (
    AssignmentAttemptOrm,
    AssignmentEvaluationOrm,
    AssignmentOrm,
    AssignmentVersionOrm,
)


def in_course_units(course_id: UUID) -> ColumnElement[bool]:
    modules = select(ModuleOrm.id).where(
        ModuleOrm.course_id == course_id, ModuleOrm.deleted_at.is_(None)
    )
    lessons = select(LessonOrm.id).where(
        LessonOrm.module_id.in_(modules), LessonOrm.deleted_at.is_(None)
    )
    return or_(
        and_(AssignmentOrm.unit_type == UnitType.COURSE.value, AssignmentOrm.unit_id == course_id),
        and_(AssignmentOrm.unit_type == UnitType.MODULE.value, AssignmentOrm.unit_id.in_(modules)),
        and_(AssignmentOrm.unit_type == UnitType.LESSON.value, AssignmentOrm.unit_id.in_(lessons)),
    )


def _has_passed_attempt(course_id: UUID, user_id: UUID) -> ColumnElement[bool]:
    attempt, version, evaluation = (
        AssignmentAttemptOrm,
        AssignmentVersionOrm,
        AssignmentEvaluationOrm,
    )
    policy = version.rules["evaluation_policy"].astext
    examiner = case(
        (policy == AssignmentEvaluationPolicy.AI_ONLY.value, ExaminerType.AI.value),
        (
            policy.in_(
                (
                    AssignmentEvaluationPolicy.TEACHER_ONLY.value,
                    AssignmentEvaluationPolicy.HYBRID.value,
                )
            ),
            ExaminerType.TEACHER.value,
        ),
    )
    final_result = (
        select(evaluation.result)
        .where(
            evaluation.attempt_id == attempt.id,
            evaluation.examiner_type == examiner,
            evaluation.status == EvaluationStatus.COMPLETED.value,
            evaluation.completed_at.is_not(None),
            evaluation.deleted_at.is_(None),
        )
        .order_by(evaluation.completed_at.desc(), evaluation.id)
        .limit(1)
        .correlate(attempt, version)
        .scalar_subquery()
    )
    return (
        select(attempt.id)
        .join(
            version,
            and_(version.id == attempt.version_id, version.assignment_id == attempt.assignment_id),
        )
        .join(MemberOrm, MemberOrm.id == attempt.member_id)
        .where(
            attempt.assignment_id == AssignmentOrm.id,
            attempt.status == AttemptStatus.SUBMITTED.value,
            attempt.deleted_at.is_(None),
            MemberOrm.course_id == course_id,
            MemberOrm.user_id == user_id,
            MemberOrm.deleted_at.is_(None),
            final_result == EvaluationResult.PASSED.value,
        )
        .correlate(AssignmentOrm)
        .exists()
    )


class SqlAssignmentRepository(SqlAlchemyRepository[Assignment, AssignmentOrm]):
    model = AssignmentOrm
    data_mapper = AssignmentMapper  # pyright: ignore[reportAssignmentType]

    async def list_ids_for_unit(
        self,
        unit_id: UUID,
        course_version: int,
        assignment_type: AssignmentType,
    ) -> list[UUID]:
        stmt = select(self.model.id).where(
            self.model.unit_id == unit_id,
            self.model.type == assignment_type,
            self.model.deleted_at.is_(None),
        )

        has_version = (
            select(AssignmentVersionOrm.id)
            .where(
                AssignmentVersionOrm.assignment_id == self.model.id,
                AssignmentVersionOrm.version == course_version,
                AssignmentVersionOrm.deleted_at.is_(None),
            )
            .exists()
        )
        stmt = stmt.where(
            self.model.status == AssignmentStatus.PUBLISHED.value,
            has_version,
        )

        return list((await self._session.scalars(stmt)).all())
