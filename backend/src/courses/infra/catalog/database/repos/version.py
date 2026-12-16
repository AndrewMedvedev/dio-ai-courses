from copy import deepcopy
from datetime import UTC, datetime
from uuid import UUID, uuid4

from ddf.application.dtos import OffsetPagination, Page, Sort
from ddf.application.exceptions import NotFoundError
from ddf.infra.database.sqlalchemy import SqlAlchemyRepository
from ddf.infra.database.sqlalchemy.utils import paginate
from sqlalchemy import DateTime, Integer, exists, func, or_, select, update
from sqlalchemy.orm import aliased

from src.courses.domain.assessment.enums import AssignmentStatus, AssignmentType, UnitType
from src.courses.domain.catalog.entities import CourseVersion
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.infra.assessment.database.models import (
    AssignmentAttemptOrm,
    AssignmentEvaluationOrm,
    AssignmentOrm,
    AssignmentVersionOrm,
)
from src.courses.infra.enrollment.database.models import MemberOrm
from src.courses.infra.learning.database.models import (
    LessonProgressOrm,
    LessonTheorySessionOrm,
    ModuleProgressOrm,
)

from ..mappers import CourseVersionMapper
from ..models import CourseVersionOrm, LessonOrm, ModuleOrm


class SqlCourseVersionRepository(SqlAlchemyRepository[CourseVersion, CourseVersionOrm]):
    model = CourseVersionOrm
    data_mapper = CourseVersionMapper

    async def read(self, version_id: UUID) -> CourseVersion | None:
        model = await self._session.get(self.model, version_id)
        if model is None or model.deleted_at is not None:
            return None
        return self.data_mapper.from_model(model)

    async def read_for_course(self, course_id: UUID, version_id: UUID) -> CourseVersion | None:
        stmt = select(self.model).where(
            self.model.id == version_id,
            self.model.course_id == course_id,
            self.model.deleted_at.is_(None),
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return self.data_mapper.from_model(model) if model is not None else None

    async def list_for_course(
        self, course_id: UUID, pagination: OffsetPagination
    ) -> Page[CourseVersion]:
        stmt = select(self.model).where(
            self.model.course_id == course_id,
            self.model.deleted_at.is_(None),
        )
        return await paginate(
            session=self._session,
            model=self.model,
            stmt=stmt,
            pagination=pagination,
            from_model=self.data_mapper.from_model,
            sort=Sort(field="version", direction="desc"),
        )

    async def current_draft(self, course_id: UUID, *, lock: bool = False) -> CourseVersion | None:
        stmt = select(self.model).where(
            self.model.course_id == course_id,
            self.model.status == CourseVersionStatus.DRAFT.value,
            self.model.deleted_at.is_(None),
        )
        if lock:
            stmt = stmt.with_for_update()
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return self.data_mapper.from_model(model) if model is not None else None

    async def working(self, course_id: UUID, *, lock: bool = False) -> CourseVersion | None:
        stmt = select(self.model).where(
            self.model.course_id == course_id,
            self.model.status.in_(
                (CourseVersionStatus.DRAFT.value, CourseVersionStatus.IN_GENERATION.value)
            ),
            self.model.deleted_at.is_(None),
        )
        if lock:
            stmt = stmt.with_for_update()
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return self.data_mapper.from_model(model) if model is not None else None

    async def published(self, course_id: UUID) -> CourseVersion | None:
        stmt = select(self.model).where(
            self.model.course_id == course_id,
            self.model.status == CourseVersionStatus.PUBLISHED.value,
            self.model.deleted_at.is_(None),
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return self.data_mapper.from_model(model) if model is not None else None

    async def next_number(self, course_id: UUID) -> int:
        current = await self._session.scalar(
            select(func.max(self.model.version)).where(self.model.course_id == course_id)
        )
        return (current or 0) + 1

    async def active_count(self, course_id: UUID) -> int:
        value = await self._session.scalar(
            select(func.count())
            .select_from(self.model)
            .where(
                self.model.course_id == course_id,
                self.model.deleted_at.is_(None),
            )
        )
        return int(value or 0)

    async def create(self, version: CourseVersion) -> None:
        self._session.add(self.data_mapper.to_model(version))

    async def update(self, version: CourseVersion) -> None:
        await self._session.merge(self.data_mapper.to_model(version))

    async def lock_for_update(self, course_id: UUID, version_id: UUID) -> CourseVersion | None:
        stmt = (
            select(self.model)
            .where(
                self.model.course_id == course_id,
                self.model.id == version_id,
                self.model.deleted_at.is_(None),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return self.data_mapper.from_model(model) if model is not None else None

    async def delete_draft(self, version_id: UUID) -> None:
        stmt = (
            select(self.model)
            .where(self.model.id == version_id, self.model.deleted_at.is_(None))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        if model is None:
            raise NotFoundError(f"Course version {version_id} not found")
        if model.status != CourseVersionStatus.DRAFT.value:
            raise ValueError("Only draft course versions can be deleted")

        module_ids = select(ModuleOrm.id).where(ModuleOrm.course_version_id == version_id)
        lesson_ids = (
            select(LessonOrm.id)
            .join(ModuleOrm, ModuleOrm.id == LessonOrm.module_id)
            .where(ModuleOrm.course_version_id == version_id)
        )
        assignment_ids = select(AssignmentOrm.id).where(
            AssignmentOrm.course_version_id == version_id
        )
        has_results = (
            exists(select(MemberOrm.id).where(MemberOrm.course_version_id == version_id))
            | exists(
                select(AssignmentAttemptOrm.id).where(
                    AssignmentAttemptOrm.assignment_id.in_(assignment_ids)
                )
            )
            | exists(
                select(AssignmentEvaluationOrm.id)
                .join(
                    AssignmentAttemptOrm,
                    AssignmentAttemptOrm.id == AssignmentEvaluationOrm.attempt_id,
                )
                .where(AssignmentAttemptOrm.assignment_id.in_(assignment_ids))
            )
        )
        has_learning_state = (
            exists(select(ModuleProgressOrm.id).where(ModuleProgressOrm.module_id.in_(module_ids)))
            | exists(
                select(LessonProgressOrm.id).where(LessonProgressOrm.lesson_id.in_(lesson_ids))
            )
            | exists(
                select(LessonTheorySessionOrm.id).where(
                    LessonTheorySessionOrm.lesson_id.in_(lesson_ids)
                )
            )
        )
        if await self._session.scalar(select(has_results | has_learning_state)):
            raise ValueError("Course version has learning results and cannot be deleted")

        deleted_at = datetime.now(UTC)
        await self._session.execute(
            update(AssignmentVersionOrm)
            .where(AssignmentVersionOrm.assignment_id.in_(assignment_ids))
            .values(deleted_at=deleted_at)
        )
        await self._session.execute(
            update(AssignmentOrm)
            .where(AssignmentOrm.course_version_id == version_id)
            .values(deleted_at=deleted_at)
        )
        await self._session.execute(
            update(LessonOrm)
            .where(LessonOrm.module_id.in_(module_ids))
            .values(deleted_at=deleted_at)
        )
        await self._session.execute(
            update(ModuleOrm)
            .where(ModuleOrm.course_version_id == version_id)
            .values(deleted_at=deleted_at)
        )
        model.deleted_at = deleted_at

    async def publish_readiness(
        self,
        version_id: UUID,
        *,
        practice_enabled: bool,
        tests_enabled: bool,
    ) -> dict[str, int]:
        modules = int(
            await self._session.scalar(
                select(func.count())
                .select_from(ModuleOrm)
                .where(ModuleOrm.course_version_id == version_id, ModuleOrm.deleted_at.is_(None))
            )
            or 0
        )
        lessons = int(
            await self._session.scalar(
                select(func.count())
                .select_from(LessonOrm)
                .join(ModuleOrm, ModuleOrm.id == LessonOrm.module_id)
                .where(
                    ModuleOrm.course_version_id == version_id,
                    ModuleOrm.deleted_at.is_(None),
                    LessonOrm.deleted_at.is_(None),
                )
            )
            or 0
        )
        empty_modules = int(
            await self._session.scalar(
                select(func.count())
                .select_from(ModuleOrm)
                .where(
                    ModuleOrm.course_version_id == version_id,
                    ModuleOrm.deleted_at.is_(None),
                    ~select(LessonOrm.id)
                    .where(
                        LessonOrm.module_id == ModuleOrm.id,
                        LessonOrm.deleted_at.is_(None),
                    )
                    .exists(),
                )
            )
            or 0
        )
        drafts = int(
            await self._session.scalar(
                select(func.count())
                .select_from(AssignmentOrm)
                .where(
                    AssignmentOrm.course_version_id == version_id,
                    AssignmentOrm.status == AssignmentStatus.DRAFT.value,
                    AssignmentOrm.deleted_at.is_(None),
                )
            )
            or 0
        )

        async def missing_assignment(assignment_type: AssignmentType) -> int:
            newer_version = aliased(AssignmentVersionOrm)
            return int(
                await self._session.scalar(
                    select(func.count())
                    .select_from(LessonOrm)
                    .join(ModuleOrm, ModuleOrm.id == LessonOrm.module_id)
                    .where(
                        ModuleOrm.course_version_id == version_id,
                        ModuleOrm.deleted_at.is_(None),
                        LessonOrm.deleted_at.is_(None),
                        ~select(AssignmentOrm.id)
                        .where(
                            AssignmentOrm.course_version_id == version_id,
                            AssignmentOrm.unit_type == UnitType.LESSON.value,
                            AssignmentOrm.unit_id == LessonOrm.id,
                            AssignmentOrm.type == assignment_type.value,
                            AssignmentOrm.status == AssignmentStatus.PUBLISHED.value,
                            AssignmentOrm.deleted_at.is_(None),
                            exists(
                                select(AssignmentVersionOrm.id).where(
                                    AssignmentVersionOrm.assignment_id == AssignmentOrm.id,
                                    AssignmentVersionOrm.deleted_at.is_(None),
                                    (
                                        AssignmentVersionOrm.rules["max_attempts"]
                                        .as_string()
                                        .cast(Integer)
                                        > 0
                                    )
                                    | (
                                        AssignmentVersionOrm.rules["max_attempts"]
                                        .as_string()
                                        .is_(None)
                                    ),
                                    (
                                        AssignmentVersionOrm.rules["due_at"]
                                        .as_string()
                                        .cast(DateTime(timezone=True))
                                        > func.now()
                                    )
                                    | (AssignmentVersionOrm.rules["due_at"].as_string().is_(None)),
                                    ~exists(
                                        select(newer_version.id).where(
                                            newer_version.assignment_id
                                            == AssignmentVersionOrm.assignment_id,
                                            newer_version.deleted_at.is_(None),
                                            newer_version.version > AssignmentVersionOrm.version,
                                        )
                                    ),
                                )
                            ),
                        )
                        .exists(),
                    )
                )
                or 0
            )

        invalid_assignments = int(
            await self._session.scalar(
                select(func.count())
                .select_from(AssignmentOrm)
                .where(
                    AssignmentOrm.course_version_id == version_id,
                    AssignmentOrm.status == AssignmentStatus.PUBLISHED.value,
                    AssignmentOrm.deleted_at.is_(None),
                    or_(
                        (AssignmentOrm.unit_type == UnitType.COURSE.value)
                        & ~select(CourseVersionOrm.id)
                        .where(
                            CourseVersionOrm.id == version_id,
                            CourseVersionOrm.course_id == AssignmentOrm.unit_id,
                        )
                        .exists(),
                        (AssignmentOrm.unit_type == UnitType.MODULE.value)
                        & ~select(ModuleOrm.id)
                        .where(
                            ModuleOrm.id == AssignmentOrm.unit_id,
                            ModuleOrm.course_version_id == version_id,
                            ModuleOrm.deleted_at.is_(None),
                        )
                        .exists(),
                        (AssignmentOrm.unit_type == UnitType.LESSON.value)
                        & ~select(LessonOrm.id)
                        .join(ModuleOrm, ModuleOrm.id == LessonOrm.module_id)
                        .where(
                            LessonOrm.id == AssignmentOrm.unit_id,
                            LessonOrm.deleted_at.is_(None),
                            ModuleOrm.course_version_id == version_id,
                            ModuleOrm.deleted_at.is_(None),
                        )
                        .exists(),
                        AssignmentOrm.unit_type.notin_(
                            [UnitType.COURSE.value, UnitType.MODULE.value, UnitType.LESSON.value]
                        ),
                    ),
                )
            )
            or 0
        )
        return {
            "modules": modules,
            "lessons": lessons,
            "empty_modules": empty_modules,
            "draft_assignments": drafts,
            "missing_practice": await missing_assignment(AssignmentType.PRACTICE)
            if practice_enabled
            else 0,
            "missing_tests": await missing_assignment(AssignmentType.TEST) if tests_enabled else 0,
            "invalid_assignments": invalid_assignments,
        }

    async def clone_structure(
        self,
        source_version_id: UUID,
        target_version_id: UUID,
        *,
        copy_modules: bool,
        copy_lessons: bool,
        copy_content: bool,
        copy_assignments: bool,
    ) -> None:
        source_status = await self._session.scalar(
            select(CourseVersionOrm.status).where(
                CourseVersionOrm.id == source_version_id,
                CourseVersionOrm.deleted_at.is_(None),
            )
        )
        if source_status is None:
            raise NotFoundError(f"Course version {source_version_id} not found")

        if source_status not in (
            CourseVersionStatus.PUBLISHED.value,
            CourseVersionStatus.ARCHIVED.value,
        ):
            raise ValueError("Only published or archived versions can be copied")
        assignment_statuses = (AssignmentStatus.PUBLISHED.value,)

        module_ids: dict[UUID, UUID] = {}
        lesson_ids: dict[UUID, UUID] = {}
        pending: list[object] = []
        source_modules: list[ModuleOrm] = []
        if copy_modules:
            source_modules = list(
                (
                    await self._session.scalars(
                        select(ModuleOrm)
                        .where(
                            ModuleOrm.course_version_id == source_version_id,
                            ModuleOrm.deleted_at.is_(None),
                        )
                        .order_by(ModuleOrm.rank, ModuleOrm.id)
                    )
                ).all()
            )
            for source in source_modules:
                new_id = uuid4()
                module_ids[source.id] = new_id
                pending.append(
                    ModuleOrm(
                        id=new_id,
                        course_version_id=target_version_id,
                        title=source.title,
                        description=source.description,
                        rank=source.rank,
                        learning_objectives=deepcopy(source.learning_objectives),
                    )
                )

        if copy_lessons and source_modules:
            source_lessons = list(
                (
                    await self._session.scalars(
                        select(LessonOrm)
                        .where(
                            LessonOrm.module_id.in_([module.id for module in source_modules]),
                            LessonOrm.deleted_at.is_(None),
                        )
                        .order_by(LessonOrm.module_id, LessonOrm.rank, LessonOrm.id)
                    )
                ).all()
            )
            source_module_ids = {module.id for module in source_modules}
            for source_lesson in source_lessons:
                if source_lesson.module_id not in source_module_ids:
                    continue
                new_lesson_id = uuid4()
                lesson_ids[source_lesson.id] = new_lesson_id
                pending.append(
                    LessonOrm(
                        id=new_lesson_id,
                        module_id=module_ids[source_lesson.module_id],
                        title=source_lesson.title,
                        description=source_lesson.description,
                        rank=source_lesson.rank,
                        learning_objectives=deepcopy(source_lesson.learning_objectives),
                        estimated_time_minutes=source_lesson.estimated_time_minutes,
                        content_blocks=deepcopy(source_lesson.content_blocks)
                        if copy_content
                        else [],
                    )
                )

        if not copy_assignments:
            self._session.add_all(pending)
            return
        source_course_id = await self._session.scalar(
            select(CourseVersionOrm.course_id).where(
                CourseVersionOrm.id == source_version_id,
                CourseVersionOrm.deleted_at.is_(None),
            )
        )
        source_assignments = list(
            (
                await self._session.scalars(
                    select(AssignmentOrm)
                    .where(
                        AssignmentOrm.course_version_id == source_version_id,
                        AssignmentOrm.deleted_at.is_(None),
                        AssignmentOrm.status.in_(assignment_statuses),
                    )
                    .order_by(AssignmentOrm.id)
                )
            ).all()
        )
        for assignment in source_assignments:
            if (
                assignment.unit_type == UnitType.COURSE.value
                and assignment.unit_id != source_course_id
            ):
                raise ValueError(
                    f"Course assignment {assignment.id} is not bound to its source course"
                )
        latest_versions: dict[UUID, AssignmentVersionOrm] = {}
        if source_assignments:
            version_rows = list(
                (
                    await self._session.scalars(
                        select(AssignmentVersionOrm)
                        .where(
                            AssignmentVersionOrm.assignment_id.in_(
                                [item.id for item in source_assignments]
                            ),
                            AssignmentVersionOrm.deleted_at.is_(None),
                        )
                        .order_by(
                            AssignmentVersionOrm.assignment_id, AssignmentVersionOrm.version.desc()
                        )
                    )
                ).all()
            )
            for row in version_rows:
                latest_versions.setdefault(row.assignment_id, row)

        for source in source_assignments:
            if source.unit_type == UnitType.COURSE.value:
                new_unit_id = source.unit_id
            elif source.unit_type == UnitType.MODULE.value:
                new_unit_id = module_ids.get(source.unit_id)
            elif source.unit_type == UnitType.LESSON.value:
                new_unit_id = lesson_ids.get(source.unit_id)
            else:
                continue
            if new_unit_id is None:
                continue
            latest = latest_versions.get(source.id)
            if latest is None:
                raise ValueError(
                    f"Published assignment {source.id} has no active revision to copy"
                )
            assignment_id = uuid4()
            pending.append(
                AssignmentOrm(
                    id=assignment_id,
                    course_version_id=target_version_id,
                    type=source.type,
                    source=source.source,
                    status=source.status,
                    unit_type=source.unit_type,
                    unit_id=new_unit_id,
                )
            )
            pending.append(
                AssignmentVersionOrm(
                    id=uuid4(),
                    assignment_id=assignment_id,
                    version=1,
                    title=latest.title,
                    description=latest.description,
                    content=deepcopy(latest.content),
                    rules=deepcopy(latest.rules),
                )
            )
        self._session.add_all(pending)
