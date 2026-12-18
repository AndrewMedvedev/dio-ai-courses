from uuid import UUID

from ddf.application.dtos.pagination import OffsetPagination, Page, create_page
from ddf.infra.database.sqlalchemy.repository import SqlAlchemyRepository
from sqlalchemy import ColumnElement, and_, func, or_, select

from src.courses.application.assessment.dtos.attempt import (
    MyAttemptHistory,
    ReadAttemptBasicInfoDTO,
)
from src.courses.application.catalog.enums import AssignmentPolicy
from src.courses.domain.assessment.entities import AssignmentAttempt
from src.courses.domain.assessment.enums import (
    AssignmentStatus,
    AssignmentType,
    AttemptStatus,
    EvaluationStatus,
    ExaminerType,
    UnitType,
)
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.infra.assessment.database.assignment_unit import assignment_course_version_id
from src.courses.infra.catalog.database.models import CourseOrm, CourseVersionOrm
from src.courses.infra.enrollment.database.models import MemberOrm

from ..mappers import AssignmentAttemptMapper
from ..models import (
    AssignmentAttemptOrm,
    AssignmentEvaluationOrm,
    AssignmentOrm,
    AssignmentVersionOrm,
)
from .assignment import in_course_units


def _has_completed_review(examiner: ExaminerType) -> ColumnElement[bool]:
    attempt = AssignmentAttemptOrm
    evaluation = AssignmentEvaluationOrm

    return (
        select(evaluation.id)
        .where(
            evaluation.attempt_id == attempt.id,
            evaluation.examiner_type == examiner.value,
            evaluation.status == EvaluationStatus.COMPLETED.value,
            evaluation.completed_at.is_not(None),
            evaluation.deleted_at.is_(None),
        )
        .correlate(attempt)
        .exists()
    )


def _needs_teacher_review() -> ColumnElement[bool]:
    policy = func.coalesce(
        select(CourseVersionOrm.assignment_settings["evaluation_policy"].astext)
        .where(CourseVersionOrm.id == assignment_course_version_id())
        .correlate(AssignmentOrm)
        .scalar_subquery(),
        AssignmentPolicy.TEACHER_ONLY.value,
    )

    teacher_only = policy == AssignmentPolicy.TEACHER_ONLY.value
    hybrid_ready = and_(
        policy == AssignmentPolicy.HYBRID.value,
        _has_completed_review(ExaminerType.AI),
    )

    return and_(
        AssignmentAttemptOrm.status == AttemptStatus.SUBMITTED.value,
        ~_has_completed_review(ExaminerType.TEACHER),
        or_(teacher_only, hybrid_ready),
    )


class SqlAssignmentAttemptRepository(
    SqlAlchemyRepository[AssignmentAttempt, AssignmentAttemptOrm]
):
    model = AssignmentAttemptOrm
    data_mapper = AssignmentAttemptMapper  # pyright: ignore[reportAssignmentType]

    async def read(self, entity_id: UUID) -> AssignmentAttempt | None:
        model = await self._session.scalar(
            select(self.model).where(
                self.model.id == entity_id,
                self.model.deleted_at.is_(None),
            )
        )
        return None if model is None else self.data_mapper.from_model(model)

    async def read_for_lock(self, attempt_id: UUID) -> AssignmentAttempt | None:
        stmt = (
            select(self.model)
            .where(
                self.model.id == attempt_id,
                self.model.deleted_at.is_(None),
            )
            .with_for_update(of=self.model)
            .execution_options(populate_existing=True)
        )
        model = await self._session.scalar(stmt)
        return None if model is None else self.data_mapper.from_model(model)

    async def read_in_progress_attempt(
        self,
        member_id: UUID,
        unit_id: UUID,
        *,
        unit_type: UnitType,
        assignment_type: AssignmentType,
        course_version_id: UUID,
    ) -> AssignmentAttempt | None:
        stmt = (
            select(self.model)
            .join(self.model.assignment)
            .join(self.model.version)
            .where(
                self.model.member_id == member_id,
                self.model.status == AttemptStatus.IN_PROGRESS.value,
                self.model.deleted_at.is_(None),
                AssignmentOrm.unit_id == unit_id,
                AssignmentOrm.unit_type == unit_type.value,
                AssignmentOrm.type == assignment_type.value,
                AssignmentOrm.status == AssignmentStatus.PUBLISHED.value,
                AssignmentOrm.deleted_at.is_(None),
                assignment_course_version_id() == course_version_id,
                AssignmentVersionOrm.id == self.model.version_id,
                AssignmentVersionOrm.assignment_id == AssignmentOrm.id,
                AssignmentVersionOrm.deleted_at.is_(None),
            )
            .order_by(self.model.created_at.desc(), self.model.id.desc())
            .limit(1)
        )
        model = await self._session.scalar(stmt)
        return None if model is None else self.data_mapper.from_model(model)

    async def lock_student(self, course_id: UUID, member_id: UUID, user_id: UUID) -> bool:
        # Стабильная строка для блокировки даже до появления первой попытки.
        stmt = (
            select(MemberOrm.id)
            .where(
                MemberOrm.id == member_id,
                MemberOrm.course_id == course_id,
                MemberOrm.user_id == user_id,
                MemberOrm.role == MemberRole.STUDENT.value,
                MemberOrm.deleted_at.is_(None),
            )
            .with_for_update()
        )
        return await self._session.scalar(stmt) is not None

    async def read_last_for_version(
        self,
        assignment_id: UUID,
        version_id: UUID,
        member_id: UUID,
    ) -> AssignmentAttempt | None:
        # Номер удалённой попытки остаётся занятым по UNIQUE в БД.
        stmt = (
            select(self.model)
            .where(
                self.model.assignment_id == assignment_id,
                self.model.version_id == version_id,
                self.model.member_id == member_id,
            )
            .order_by(self.model.attempt.desc())
            .limit(1)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        model = await self._session.scalar(stmt)
        return None if model is None else self.data_mapper.from_model(model)

    async def read_course_attempts(
        self,
        course_id: UUID,
        pagination: OffsetPagination,
        *,
        needs_review: bool | None = None,
    ) -> Page[ReadAttemptBasicInfoDTO]:
        attempt = self.model

        stmt = (
            select(
                attempt.id,
                attempt.assignment_id,
                attempt.version_id,
                attempt.member_id,
                CourseVersionOrm.id.label("course_version_id"),
                CourseVersionOrm.version.label("course_version"),
            )
            .join(attempt.assignment)
            .join(attempt.version)
            .join(MemberOrm, MemberOrm.id == attempt.member_id)
            .join(CourseOrm, CourseOrm.id == MemberOrm.course_id)
            .join(
                CourseVersionOrm,
                CourseVersionOrm.id == assignment_course_version_id(),
            )
            .where(
                attempt.deleted_at.is_(None),
                AssignmentOrm.deleted_at.is_(None),
                AssignmentVersionOrm.deleted_at.is_(None),
                AssignmentVersionOrm.assignment_id == AssignmentOrm.id,
                CourseVersionOrm.course_id == course_id,
                MemberOrm.course_version_id == CourseVersionOrm.id,
                MemberOrm.role == MemberRole.STUDENT.value,
                MemberOrm.deleted_at.is_(None),
                CourseVersionOrm.status.in_(
                    (CourseVersionStatus.PUBLISHED.value, CourseVersionStatus.ARCHIVED.value)
                ),
                CourseOrm.id == course_id,
                CourseOrm.deleted_at.is_(None),
                in_course_units(course_id),
            )
        )

        if needs_review is not None:
            stmt = stmt.where(_needs_teacher_review().is_(needs_review))

        total = await self._session.scalar(select(func.count()).select_from(stmt.subquery())) or 0

        if pagination.offset >= total:
            return create_page(pagination, [], total=total)

        result = await self._session.execute(
            stmt.order_by(attempt.created_at.desc(), attempt.id.desc())
            .offset(pagination.offset)
            .limit(pagination.size)
        )
        items = [ReadAttemptBasicInfoDTO.model_validate(row) for row in result.mappings()]
        return create_page(pagination, items, total=total)

    async def read_member_unit_attempts(
        self,
        *,
        course_id: UUID,
        member_id: UUID,
        unit_id: UUID,
        unit_type: UnitType,
        assignment_type: AssignmentType,
        pagination: OffsetPagination,
    ) -> Page[MyAttemptHistory]:
        attempt = self.model

        stmt = (
            select(
                attempt.id,
                attempt.assignment_id,
                attempt.version_id,
                attempt.member_id,
                attempt.attempt,
                attempt.status,
                attempt.created_at,
                AssignmentVersionOrm.title,
            )
            .select_from(attempt)
            .join(attempt.assignment)
            .join(attempt.version)
            .join(MemberOrm, MemberOrm.id == attempt.member_id)
            .where(
                attempt.member_id == member_id,
                AssignmentOrm.unit_id == unit_id,
                AssignmentOrm.unit_type == unit_type.value,
                AssignmentOrm.type == assignment_type.value,
                in_course_units(course_id),
                attempt.deleted_at.is_(None),
                MemberOrm.deleted_at.is_(None),
                MemberOrm.course_version_id == assignment_course_version_id(),
                AssignmentOrm.deleted_at.is_(None),
                AssignmentVersionOrm.deleted_at.is_(None),
                AssignmentVersionOrm.assignment_id == AssignmentOrm.id,
            )
        )

        total = await self._session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        if pagination.offset >= total:
            return create_page(pagination, [], total=total)

        rows = await self._session.execute(
            stmt.order_by(attempt.created_at.desc(), attempt.id.desc())
            .offset(pagination.offset)
            .limit(pagination.size)
        )
        items = [MyAttemptHistory.model_validate(row) for row in rows.mappings()]
        return create_page(pagination, items, total=total)
