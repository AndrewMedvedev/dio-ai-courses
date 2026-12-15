from copy import deepcopy
from datetime import UTC, datetime
from uuid import UUID, uuid4

from ddf.application.dtos import OffsetPagination, Page, Sort
from ddf.application.exceptions import NotFoundError
from ddf.infra.database.sqlalchemy import SqlAlchemyRepository
from ddf.infra.database.sqlalchemy.utils import paginate
from sqlalchemy import func, select

from src.courses.domain.assessment.enums import AssignmentStatus, UnitType
from src.courses.domain.catalog.entities import CourseVersion
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.infra.assessment.database.models import AssignmentOrm, AssignmentVersionOrm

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
        stmt = select(self.model).where(self.model.id == version_id).with_for_update()
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        if model is None or model.deleted_at is not None:
            raise NotFoundError(f"Course version {version_id} not found")
        if model.status != CourseVersionStatus.DRAFT.value:
            raise ValueError("Only draft course versions can be deleted")
        model.deleted_at = datetime.now(UTC)

    async def publish_readiness(self, version_id: UUID) -> dict[str, int]:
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
        return {
            "modules": modules,
            "lessons": lessons,
            "empty_modules": empty_modules,
            "draft_assignments": drafts,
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
                self._session.add(
                    ModuleOrm(
                        id=new_id,
                        course_version_id=target_version_id,
                        title=source.title,
                        description=source.description,
                        rank=source.rank,
                        learning_objectives=deepcopy(source.learning_objectives),
                    )
                )
                if copy_lessons:
                    source_lessons = list(
                        (
                            await self._session.scalars(
                                select(LessonOrm)
                                .where(
                                    LessonOrm.module_id == source.id,
                                    LessonOrm.deleted_at.is_(None),
                                )
                                .order_by(LessonOrm.rank, LessonOrm.id)
                            )
                        ).all()
                    )
                    for source_lesson in source_lessons:
                        new_lesson_id = uuid4()
                        lesson_ids[source_lesson.id] = new_lesson_id
                        self._session.add(
                            LessonOrm(
                                id=new_lesson_id,
                                module_id=new_id,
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
            return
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
            assignment_id = uuid4()
            self._session.add(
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
            latest = await self._session.scalar(
                select(AssignmentVersionOrm)
                .where(
                    AssignmentVersionOrm.assignment_id == source.id,
                    AssignmentVersionOrm.deleted_at.is_(None),
                )
                .order_by(AssignmentVersionOrm.version.desc())
                .limit(1)
            )
            if latest is not None:
                self._session.add(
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
