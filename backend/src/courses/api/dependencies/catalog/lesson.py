from typing import Annotated, Any

from uuid import UUID

from ddf.application.events import EventDispatcher
from ddf.application.exceptions import NotFoundError
from ddf.domain.exceptions import InvalidStateError
from fastapi import Depends

from src.courses.api.dependencies.repos import (
    CourseRepoDep,
    LessonProgressRepoDep,
    LessonRepoDep,
    MemberRepoDep,
)
from src.courses.application.catalog.dtos.basic import LessonBasicInfoDTO
from src.courses.application.catalog.dtos.lesson import (
    CreateLessonDTO,
    LessonResponse,
    MoveLessonDTO,
    UpdateLessonDTO,
)
from src.courses.application.catalog.repos import (
    CourseRepository,
    CourseVersionRepository,
    LessonRepository,
    ModuleRepository,
)
from src.courses.application.learning.access import require_lesson_navigation
from src.courses.domain.catalog.entities import Lesson
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.domain.catalog.ranking import rank_between
from src.courses.domain.enrollment.entities import Member
from src.courses.domain.enrollment.vo import MemberRole
from src.iam.dependencies import CurrentIdentity
from src.shared.dependencies import DBSession
from src.shared.domain.exceptions import ForbiddenError


async def get_lesson_basic_info(repo: LessonRepository, lesson_id: UUID) -> LessonBasicInfoDTO:
    result = await repo.get_by_id_basic_info(lesson_id)
    if result is None:
        raise NotFoundError
    return result


async def read_content_blocks(repo: LessonRepository, lesson_id: UUID) -> list[dict[str, Any]]:
    lesson_exists = await repo.exists(lesson_id)
    if not lesson_exists:
        raise NotFoundError(f"Lesson with id {lesson_id} not found")
    content_blocks = await repo.get_content_blocks_by_id(lesson_id)
    if content_blocks is None:
        raise NotFoundError(f"Lesson with id {lesson_id} not found")
    return content_blocks


async def _locked_lesson_context(
    lesson_id: UUID,
    *,
    repository: LessonRepository,
    module_repository: ModuleRepository,
    course_repository: CourseRepository,
    version_repository: CourseVersionRepository,
) -> Lesson:
    initial_ownership = await repository.read_course_ownership(lesson_id)
    initial = await repository.read(lesson_id) if initial_ownership is not None else None
    if initial_ownership is None or initial is None:
        raise NotFoundError(f"Lesson with id {lesson_id} not found")

    course_id, _, version_id = initial_ownership
    if version_id is None:
        raise NotFoundError(f"Lesson with id {lesson_id} has no course version")
    course = await course_repository.lock_for_update(course_id)
    if course is None or course.is_archived:
        raise NotFoundError("Active course not found")
    version = await version_repository.lock_for_update(course_id, version_id)
    if version is None or version.status is not CourseVersionStatus.DRAFT:
        raise InvalidStateError("Materials can only be changed in a draft program")

    await repository.lock_modules({initial.module_id})
    ownership = await repository.read_course_ownership(lesson_id)
    lesson = await repository.read_active_for_update(lesson_id) if ownership is not None else None
    module_ownership = await module_repository.read_course_ownership(initial.module_id)
    module = (
        await module_repository.read_active_for_update(initial.module_id)
        if module_ownership is not None
        else None
    )
    if (
        ownership is None
        or ownership[0] != course_id
        or ownership[2] != version_id
        or lesson is None
        or lesson.module_id != initial.module_id
        or module_ownership is None
        or module_ownership[0] != course_id
        or module_ownership[2] != version_id
        or module is None
        or module.course_version_id != version_id
    ):
        raise NotFoundError("Lesson no longer belongs to the active draft program")
    return lesson


async def create_lesson(
    module_id: UUID,
    dto: CreateLessonDTO,
    *,
    repository: LessonRepository,
    module_repository: ModuleRepository,
    course_repository: CourseRepository,
    version_repository: CourseVersionRepository,
    transaction: EventDispatcher,
    session: DBSession,
) -> LessonResponse:
    try:
        ownership = await module_repository.read_course_ownership(module_id)
        if ownership is None:
            raise NotFoundError("Module not found")
        course_id, _, version_id = ownership
        if version_id is None:
            raise NotFoundError("Module has no course version")
        course = await course_repository.lock_for_update(course_id)
        if course is None or course.is_archived:
            raise NotFoundError("Active course not found")
        version = await version_repository.lock_for_update(course_id, version_id)
        if version is None or version.status is not CourseVersionStatus.DRAFT:
            raise InvalidStateError("Materials can only be changed in a draft program")
        await repository.lock_modules({module_id})
        current = await module_repository.read_course_ownership(module_id)
        module = (
            await module_repository.read_active_for_update(module_id)
            if current is not None
            else None
        )
        if current != ownership or module is None or module.course_version_id != version_id:
            raise NotFoundError("Module no longer belongs to the draft program")
        before_rank, after_rank = await repository.find_rank_bounds(
            module_id=module_id,
            before_id=dto.position.before_id,
            after_id=dto.position.after_id,
        )
        lesson = Lesson(
            module_id=module_id,
            title=dto.title,
            description=dto.description,
            rank=rank_between(before_rank, after_rank),
            learning_objectives=dto.learning_objectives,
            estimated_time_minutes=dto.estimated_time_minutes,
        )
        await repository.create(lesson)
        await transaction(lesson)
        return LessonResponse.model_validate(lesson, from_attributes=True)
    except BaseException:
        await session.rollback()
        raise


async def update_lesson(
    lesson_id: UUID,
    dto: UpdateLessonDTO,
    *,
    repository: LessonRepository,
    module_repository: ModuleRepository,
    course_repository: CourseRepository,
    version_repository: CourseVersionRepository,
    transaction: EventDispatcher,
    session: DBSession,
) -> LessonResponse:
    try:
        lesson = await _locked_lesson_context(
            lesson_id,
            repository=repository,
            module_repository=module_repository,
            course_repository=course_repository,
            version_repository=version_repository,
        )
        lesson.edit(
            title=dto.title,
            description=dto.description,
            learning_objectives=dto.learning_objectives,
            estimated_time_minutes=dto.estimated_time_minutes,
            content_blocks=(
                [block.model_dump(mode="json") for block in dto.content_blocks]
                if dto.content_blocks is not None
                else None
            ),
        )
        await repository.update(lesson)
        await transaction(lesson)
        return LessonResponse.model_validate(lesson, from_attributes=True)
    except BaseException:
        await session.rollback()
        raise


async def delete_lesson(
    repo: LessonRepository,
    transaction: EventDispatcher,
    lesson_id: UUID,
    module_repository: ModuleRepository,
    course_repository: CourseRepository,
    version_repository: CourseVersionRepository,
    session: DBSession,
) -> None:
    try:
        await _locked_lesson_context(
            lesson_id,
            repository=repo,
            module_repository=module_repository,
            course_repository=course_repository,
            version_repository=version_repository,
        )
        if await repo.has_delete_dependencies(lesson_id):
            raise InvalidStateError(
                "Lesson has assignments or learning results and cannot be deleted"
            )
        await repo.delete(lesson_id)
        await transaction()
    except BaseException:
        await session.rollback()
        raise


async def move_lesson(
    lesson_id: UUID,
    dto: MoveLessonDTO,
    *,
    repository: LessonRepository,
    module_repository: ModuleRepository,
    course_repository: CourseRepository,
    version_repository: CourseVersionRepository,
    transaction: EventDispatcher,
    session: DBSession,
) -> LessonResponse:
    try:
        initial = await repository.read(lesson_id)
        target_ownership = await module_repository.read_course_ownership(dto.module_id)
        source_ownership = await repository.read_course_ownership(lesson_id)
        if initial is None or source_ownership is None or target_ownership is None:
            raise NotFoundError("Lesson or target module not found")
        course_id, _, version_id = source_ownership
        if (
            version_id is None
            or target_ownership[0] != course_id
            or target_ownership[2] != version_id
        ):
            raise InvalidStateError("Lessons can only be moved within one draft program")

        course = await course_repository.lock_for_update(course_id)
        if course is None or course.is_archived:
            raise NotFoundError("Active course not found")
        version = await version_repository.lock_for_update(course_id, version_id)
        if version is None or version.status is not CourseVersionStatus.DRAFT:
            raise InvalidStateError("Materials can only be moved in a draft program")
        await repository.lock_modules({initial.module_id, dto.module_id})

        source_ownership = await repository.read_course_ownership(lesson_id)
        target_ownership = await module_repository.read_course_ownership(dto.module_id)
        lesson = await repository.read_active_for_update(lesson_id)
        target = await module_repository.read_active_for_update(dto.module_id)
        if (
            source_ownership is None
            or source_ownership[0] != course_id
            or source_ownership[2] != version_id
            or target_ownership is None
            or target_ownership[0] != course_id
            or target_ownership[2] != version_id
            or lesson is None
            or lesson.module_id != initial.module_id
            or target is None
            or target.course_version_id != version_id
        ):
            raise NotFoundError("Lesson or target module no longer belongs to the draft program")

        before_rank, after_rank = await repository.find_rank_bounds(
            module_id=dto.module_id,
            before_id=dto.position.before_id,
            after_id=dto.position.after_id,
            exclude_id=lesson.id,
        )
        new_rank = rank_between(before_rank, after_rank)
        lesson.module_id = dto.module_id
        lesson.rank = new_rank
        await repository.update(lesson)
        await transaction(lesson)
        return LessonResponse.model_validate(lesson, from_attributes=True)
    except BaseException:
        await session.rollback()
        raise


async def require_lesson_member(
    uid: UUID,
    identity: CurrentIdentity,
    lesson_repo: LessonRepoDep,
    member_repo: MemberRepoDep,
) -> Member:
    ownership = await lesson_repo.read_course_ownership(uid)
    if ownership is None:
        raise NotFoundError("Lesson not found")

    course_id, _, version_id = ownership
    member = await member_repo.read_active_student_for_course(
        user_id=identity.id,
        course_id=course_id,
    )
    if member is None or member.course_version_id != version_id:
        raise ForbiddenError
    return member


RequireLessonMemberDep = Annotated[Member, Depends(require_lesson_member)]


async def require_lesson_catalog_access(
    uid: UUID,
    identity: CurrentIdentity,
    lesson_repo: LessonRepoDep,
    member_repo: MemberRepoDep,
    course_repo: CourseRepoDep,
    lesson_progress_repo: LessonProgressRepoDep,
) -> None:
    ownership = await lesson_repo.read_course_ownership(uid)
    if ownership is None:
        raise NotFoundError("Lesson not found")
    course_id, creator_id, _ = ownership
    if identity.id == creator_id:
        return
    role = await member_repo.read_role(identity.id, course_id)
    if role in {MemberRole.TEACHER, MemberRole.MODERATOR}:
        return
    member = await require_lesson_member(
        uid=uid,
        identity=identity,
        lesson_repo=lesson_repo,
        member_repo=member_repo,
    )
    await require_lesson_navigation(
        lesson_id=uid,
        member=member,
        lesson_repo=lesson_repo,
        course_repo=course_repo,
        progress_repo=lesson_progress_repo,
    )


async def require_lesson_access(
    uid: UUID,
    member: RequireLessonMemberDep,
    lesson_repo: LessonRepoDep,
    course_repo: CourseRepoDep,
    lesson_progress_repo: LessonProgressRepoDep,
) -> None:
    await require_lesson_navigation(
        lesson_id=uid,
        member=member,
        lesson_repo=lesson_repo,
        course_repo=course_repo,
        progress_repo=lesson_progress_repo,
    )
