from uuid import UUID

from ddf.application.dtos import CursorPagination, Page, Sort
from ddf.infra.database.sqlalchemy import SqlAlchemyRepository
from ddf.infra.database.sqlalchemy.utils import paginate
from sqlalchemy import exists, func, select

from src.courses.domain.assessment.enums import (
    AssignmentStatus,
    AssignmentType,
    AttemptStatus,
    EvaluationResult,
    EvaluationStatus,
)
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.domain.learning.entities import CourseProgress
from src.courses.infra.assessment.database.assignment_unit import assignment_course_version_id
from src.courses.infra.assessment.database.models import (
    AssignmentAttemptOrm,
    AssignmentEvaluationOrm,
    AssignmentOrm,
    AssignmentVersionOrm,
)
from src.courses.infra.catalog.database.models import (
    CourseOrm,
    CourseVersionOrm,
    LessonOrm,
    ModuleOrm,
)
from src.courses.infra.enrollment.database.models import MemberOrm

from ..mappers import CourseProgressMapper
from ..models import CourseProgressOrm, LessonProgressOrm, ModuleProgressOrm


class SqlCourseProgressRepository(SqlAlchemyRepository[CourseProgress, CourseProgressOrm]):
    model = CourseProgressOrm
    data_mapper = CourseProgressMapper

    async def get_by_member(
        self,
        member_id: UUID,
        resource_id: UUID,
    ) -> CourseProgress | None:
        stmt = select(self.model).where(
            self.model.member_id == member_id,
            self.model.course_id == resource_id,
            self.model.deleted_at.is_(None),
        )
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        return None if model is None else self.data_mapper.from_model(model)

    async def exist_by_member(
        self,
        member_id: UUID,
        resource_id: UUID,
    ) -> bool:
        stmt = select(
            exists().where(
                self.model.member_id == member_id,
                self.model.course_id == resource_id,
            )
        )
        return bool(await self._session.scalar(stmt))

    async def count_lesson_completion(
        self,
        course_version_id: UUID,
        course_progress_id: UUID,
        *,
        practice_enabled: bool,
        tests_enabled: bool,
    ) -> tuple[int, int]:
        requirements = [LessonProgressOrm.theory_completed_at.is_not(None)]
        if practice_enabled:
            requirements.append(LessonProgressOrm.practice_completed_at.is_not(None))
        if tests_enabled:
            requirements.append(LessonProgressOrm.test_completed_at.is_not(None))

        lesson_completed = exists(
            select(1)
            .select_from(LessonProgressOrm)
            .join(
                ModuleProgressOrm,
                ModuleProgressOrm.id == LessonProgressOrm.module_progress_id,
            )
            .where(
                ModuleProgressOrm.course_progress_id == course_progress_id,
                ModuleProgressOrm.module_id == ModuleOrm.id,
                ModuleProgressOrm.deleted_at.is_(None),
                LessonProgressOrm.lesson_id == LessonOrm.id,
                LessonProgressOrm.deleted_at.is_(None),
                *requirements,
            )
        )
        valid_binding = exists(
            select(1)
            .select_from(CourseProgressOrm)
            .join(MemberOrm, MemberOrm.id == CourseProgressOrm.member_id)
            .join(CourseOrm, CourseOrm.id == CourseProgressOrm.course_id)
            .join(CourseVersionOrm, CourseVersionOrm.id == MemberOrm.course_version_id)
            .where(
                CourseProgressOrm.id == course_progress_id,
                CourseProgressOrm.deleted_at.is_(None),
                CourseProgressOrm.course_id == CourseOrm.id,
                MemberOrm.course_id == CourseProgressOrm.course_id,
                CourseVersionOrm.course_id == CourseOrm.id,
                CourseVersionOrm.id == course_version_id,
                CourseVersionOrm.status.in_(("published", "archived")),
                CourseVersionOrm.deleted_at.is_(None),
                CourseOrm.deleted_at.is_(None),
                MemberOrm.deleted_at.is_(None),
                MemberOrm.role == MemberRole.MEMBER.value,
            )
        )

        stmt = (
            select(func.count(LessonOrm.id).filter(lesson_completed), func.count(LessonOrm.id))
            .select_from(LessonOrm)
            .join(ModuleOrm, ModuleOrm.id == LessonOrm.module_id)
            .where(
                ModuleOrm.course_version_id == course_version_id,
                ModuleOrm.deleted_at.is_(None),
                LessonOrm.deleted_at.is_(None),
                valid_binding,
            )
        )
        completed_count, total_count = (await self._session.execute(stmt)).one()
        return completed_count, total_count

    async def count_assignment_completion(
        self,
        course_version_id: UUID,
        member_id: UUID,
        *,
        practice_enabled: bool,
        tests_enabled: bool,
    ) -> tuple[int, int]:
        enabled = []
        if practice_enabled:
            enabled.append(AssignmentType.PRACTICE)
        if tests_enabled:
            enabled.append(AssignmentType.TEST)
        if not enabled:
            return 0, 0

        latest_version = (
            select(AssignmentVersionOrm.id)
            .where(
                AssignmentVersionOrm.assignment_id == AssignmentOrm.id,
                AssignmentVersionOrm.deleted_at.is_(None),
            )
            .order_by(AssignmentVersionOrm.version.desc())
            .limit(1)
            .correlate(AssignmentOrm)
            .scalar_subquery()
        )
        passed = exists(
            select(1)
            .select_from(AssignmentAttemptOrm)
            .join(
                AssignmentEvaluationOrm,
                AssignmentEvaluationOrm.attempt_id == AssignmentAttemptOrm.id,
            )
            .where(
                AssignmentAttemptOrm.member_id == member_id,
                AssignmentAttemptOrm.assignment_id == AssignmentOrm.id,
                AssignmentAttemptOrm.version_id == AssignmentVersionOrm.id,
                AssignmentAttemptOrm.status == AttemptStatus.SUBMITTED,
                AssignmentAttemptOrm.deleted_at.is_(None),
                AssignmentEvaluationOrm.status == EvaluationStatus.COMPLETED,
                AssignmentEvaluationOrm.result == EvaluationResult.PASSED,
                AssignmentEvaluationOrm.deleted_at.is_(None),
            )
        )
        stmt = (
            select(func.count().filter(passed), func.count())
            .select_from(AssignmentOrm)
            .join(AssignmentVersionOrm, AssignmentVersionOrm.id == latest_version)
            .join(MemberOrm, MemberOrm.course_version_id == assignment_course_version_id())
            .where(
                MemberOrm.id == member_id,
                MemberOrm.course_version_id == course_version_id,
                MemberOrm.role == MemberRole.MEMBER,
                MemberOrm.deleted_at.is_(None),
                AssignmentOrm.status == AssignmentStatus.PUBLISHED,
                AssignmentOrm.deleted_at.is_(None),
                AssignmentOrm.type.in_(enabled),
            )
        )
        completed, total = (await self._session.execute(stmt)).one()
        return completed, total

    async def find_by_course(
        self,
        course_id: UUID,
        pagination: CursorPagination,
    ) -> Page[CourseProgress]:
        """Возвращает прогресс всех участников курса."""
        stmt = (
            select(self.model)
            .join(MemberOrm, MemberOrm.id == self.model.member_id)
            .join(CourseOrm, CourseOrm.id == self.model.course_id)
            .join(CourseVersionOrm, CourseVersionOrm.id == MemberOrm.course_version_id)
            .where(
                self.model.course_id == course_id,
                self.model.deleted_at.is_(None),
                MemberOrm.course_id == course_id,
                MemberOrm.course_id == self.model.course_id,
                MemberOrm.role == MemberRole.MEMBER.value,
                MemberOrm.deleted_at.is_(None),
                self.model.course_id == CourseOrm.id,
                CourseOrm.deleted_at.is_(None),
                CourseVersionOrm.course_id == CourseOrm.id,
                CourseVersionOrm.status.in_(("published", "archived")),
                CourseVersionOrm.deleted_at.is_(None),
            )
        )
        return await paginate(
            session=self._session,
            model=self.model,
            stmt=stmt,
            pagination=pagination,
            from_model=self.data_mapper.from_model,
            sort=Sort(field="created_at", direction="desc"),
        )

    async def read_course_ownership(
        self,
        uid: UUID,
    ) -> tuple[UUID, UUID] | None:
        stmt = (
            select(
                CourseOrm.id.label("course_id"),
                CourseOrm.creator_id,
            )
            .select_from(self.model)
            .join(CourseOrm, CourseOrm.id == self.model.course_id)
            .where(self.model.id == uid)
        )

        row = (await self._session.execute(stmt)).one_or_none()

        return (row.course_id, row.creator_id) if row is not None else None
