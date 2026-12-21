from typing import Annotated

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from uuid import UUID

from langchain_core.runnables import RunnableConfig
from sqlalchemy.ext.asyncio import AsyncSession
from taskiq import Context as TaskiqContext
from taskiq import TaskiqDepends
from taskiq_cancellation import CancellationType

from src.core.tkq import cancellation_backend, taskiq_broker
from src.courses.ai.helper import invoke_or_resume
from src.courses.ai.schemas.contexts import Context, GenerationContext
from src.courses.api.dependencies.agents import (
    CourseAgentDep,
    LessonAgentDep,
    ModuleAgentDep,
)
from src.courses.api.dependencies.repos import (
    CourseVersionRepoDep,
    GenerationSessionRepoDep,
    LessonRepoDep,
    ModuleRepoDep,
    VectorRepoDep,
)
from src.courses.application.catalog.positioning import resolve_rank
from src.courses.application.catalog.repos.version import CourseVersionRepository
from src.courses.application.generation.repos import GenerationSessionRepository
from src.courses.domain.catalog.enums import CourseVersionStatus
from src.courses.domain.generation.enums import GenerationStatus
from src.courses.infra.catalog.formatting import get_lesson_context
from src.shared.dependencies import DBSession

logger = logging.getLogger(__name__)

TaskiqContextDep = Annotated[
    TaskiqContext,
    TaskiqDepends(TaskiqContext),
]

RETRY_OPTS = {
    "retry_on_error": True,
    "max_retries": 5,
    "delay": 10,
    "timeout": 5 * 60 * 60,
}


@dataclass(slots=True)
class GenerationOutcome:
    incomplete: bool = False


@asynccontextmanager
async def generation_lifecycle(
    repo: GenerationSessionRepository,
    session: AsyncSession,
    taskiq_context: TaskiqContext,
    version_repo: CourseVersionRepository | None = None,
    course_version_id: UUID | None = None,
) -> AsyncIterator[GenerationOutcome | None]:
    """Управляет жизненным циклом генерации и терминальными статусами."""
    task_id = taskiq_context.message.task_id

    async def finalize(status: GenerationStatus) -> bool:
        from_statuses = (
            {GenerationStatus.RUNNING, GenerationStatus.CANCELLING}
            if status is GenerationStatus.CANCELLED
            else {GenerationStatus.RUNNING}
        )

        changed = await repo.transition(
            task_id,
            from_statuses=from_statuses,
            to_status=status,
        )

        if not changed:
            return False

        if (
            status in {GenerationStatus.FAILED, GenerationStatus.CANCELLED}
            and version_repo is not None
            and course_version_id is not None
        ):
            version = await version_repo.read(course_version_id)
            if version is not None and version.status == CourseVersionStatus.IN_GENERATION:
                version.change_status(CourseVersionStatus.DRAFT)
                await version_repo.update(version)

        await session.commit()

        logger.info(
            "Generation finalized: task_id=%s status=%s",
            task_id,
            status.value,
        )
        return True

    started = await repo.transition(
        task_id,
        from_statuses={GenerationStatus.PENDING, GenerationStatus.RUNNING},
        to_status=GenerationStatus.RUNNING,
    )

    if not started:
        if not await finalize(GenerationStatus.CANCELLED):
            await session.rollback()
        logger.info("Skipping generation: task_id=%s", task_id)
        yield None
        return

    await session.commit()
    logger.info("Generation started: task_id=%s", task_id)

    try:
        outcome = GenerationOutcome()
        yield outcome
        status = GenerationStatus.INCOMPLETE if outcome.incomplete else GenerationStatus.COMPLETED
        if not await finalize(status) and not await finalize(GenerationStatus.CANCELLED):
            await session.rollback()
    except asyncio.CancelledError:
        await session.rollback()
        if not await finalize(GenerationStatus.CANCELLED):
            await session.rollback()
            logger.warning(
                "Generation interrupted without cancellation request: task_id=%s",
                task_id,
            )
        raise
    except Exception:
        await session.rollback()
        await _handle_generation_exception(
            task_id=task_id,
            taskiq_context=taskiq_context,
            finalize=finalize,
            session=session,
        )
        raise


async def _handle_generation_exception(
    task_id: str,
    taskiq_context: TaskiqContext,
    finalize,
    session: AsyncSession,
) -> None:
    retries_left = int(taskiq_context.message.labels.get("retries_left", 0))

    logger.exception(
        "Generation failed: task_id=%s retries_left=%s",
        task_id,
        retries_left,
    )

    if retries_left > 0:
        logger.info(
            "Generation will be retried: task_id=%s retries_left=%s",
            task_id,
            retries_left,
        )
        return

    finalized = await finalize(GenerationStatus.FAILED) or await finalize(
        GenerationStatus.CANCELLED
    )
    if not finalized:
        await session.rollback()


@taskiq_broker.task(
    task_name="courses.generate_course",
    **RETRY_OPTS,
)
@cancellation_backend.cancellable(cancellation_type=CancellationType.EDGE)
async def generate_course(
    context: GenerationContext,
    agent: CourseAgentDep,
    taskiq_context: TaskiqContextDep,
    repo: GenerationSessionRepoDep,
    version_repo: CourseVersionRepoDep,
    session: DBSession,
) -> dict[str, UUID] | None:
    async with generation_lifecycle(
        repo=repo,
        session=session,
        taskiq_context=taskiq_context,
        version_repo=version_repo,
        course_version_id=context.course_version_id,
    ) as outcome:
        if outcome is None:
            return None

        task_id = taskiq_context.message.task_id

        config = RunnableConfig(
            configurable={
                "thread_id": f"course:{context.course_version_id}:task:{task_id}",
            }
        )

        result = await invoke_or_resume(
            required_keys=("course", "version"),
            graph=agent,
            input_data={
                "generation_context": Context.model_validate(context.model_dump()),
            },
            config=config,
        )
        outcome.incomplete = result.get("incomplete", False)

        return {
            "course_version_id": context.course_version_id,
        }


@taskiq_broker.task(
    task_name="courses.generate_module",
    **RETRY_OPTS,
)
@cancellation_backend.cancellable(cancellation_type=CancellationType.EDGE)
async def generate_module(
    context: GenerationContext,
    audience_description: str,
    learning_objectives: list[str],
    description: str,
    agent: ModuleAgentDep,
    taskiq_context: TaskiqContextDep,
    repo: GenerationSessionRepoDep,
    module_repo: ModuleRepoDep,
    session: DBSession,
) -> dict[str, UUID | str] | None:
    async with generation_lifecycle(
        repo=repo,
        session=session,
        taskiq_context=taskiq_context,
    ) as outcome:
        if outcome is None:
            return None

        task_id = taskiq_context.message.task_id

        config = RunnableConfig(
            configurable={
                "thread_id": (f"course:{context.course_version_id}:module:task:{task_id}"),
            }
        )

        snapshot = await agent.aget_state(config)
        rank = snapshot.values.get("rank")

        if rank is None:
            siblings = await module_repo.list_positions(context.course_version_id)
            rank = resolve_rank(siblings, context.position)

        result = await invoke_or_resume(
            graph=agent,
            required_keys=("module",),
            input_data={
                "generation_context": context,
                "audience_description": audience_description,
                "learning_objectives": learning_objectives,
                "rank": rank,
                "module_description": description,
            },
            config=config,
        )
        outcome.incomplete = result.get("incomplete", False)

        return {
            "course_version_id": context.course_version_id,
            "module_rank": result["module"].rank,
        }


@taskiq_broker.task(
    task_name="courses.generate_lesson",
    **RETRY_OPTS,
)
@cancellation_backend.cancellable(cancellation_type=CancellationType.EDGE)
async def generate_lesson(
    context: GenerationContext,
    audience_description: str,
    learning_objectives: list[str],
    description: str,
    agent: LessonAgentDep,
    taskiq_context: TaskiqContextDep,
    repo: GenerationSessionRepoDep,
    lesson_repo: LessonRepoDep,
    session: DBSession,
) -> dict[str, UUID | str] | None:
    async with generation_lifecycle(
        repo=repo,
        session=session,
        taskiq_context=taskiq_context,
    ) as outcome:
        if outcome is None:
            return None

        if context.module_id is None:
            raise ValueError("Module ID is required for lesson generation")

        task_id = taskiq_context.message.task_id

        config = RunnableConfig(
            configurable={
                "thread_id": (
                    f"course:{context.course_version_id}"
                    f":module:{context.module_id}"
                    f":lesson:task:{task_id}"
                ),
            }
        )

        snapshot = await agent.aget_state(config)
        rank = snapshot.values.get("rank")

        if rank is None:
            siblings = await lesson_repo.list_positions(context.module_id)
            rank = resolve_rank(siblings, context.position)

        result = await invoke_or_resume(
            graph=agent,
            required_keys=("lesson",),
            input_data={
                "generation_context": context,
                "module_id": context.module_id,
                "audience_description": audience_description,
                "learning_objectives": learning_objectives,
                "rank": rank,
                "lesson_description": description,
            },
            config=config,
        )
        outcome.incomplete = result.get("incomplete", False)

        return {
            "course_version_id": context.course_version_id,
            "module_id": context.module_id,
            "lesson_rank": result["lesson"].rank,
        }


@taskiq_broker.task(
    task_name="courses.index_lesson",
    retry_on_error=True,
    max_retries=2,
    delay=5,
    timeout=60,
)
async def index_lesson(
    course_version_id: UUID,
    lesson_id: UUID,
    lesson_repo: LessonRepoDep,
    vector_repo: VectorRepoDep,
) -> None:
    logger.info(
        "Starting lesson indexing: course_version_id=%s lesson_id=%s",
        course_version_id,
        lesson_id,
    )

    lesson = await lesson_repo.read(lesson_id)

    if lesson is None:
        logger.warning("Cannot index lesson %s: lesson not found", lesson_id)
        return

    try:
        lesson_text = get_lesson_context(lesson)
        document_id = f"lesson:{course_version_id}:{lesson.id}"

        await vector_repo.create(
            text=lesson_text,
            document_id=document_id,
            metadata={
                "course_version_id": str(course_version_id),
                "lesson_id": str(lesson.id),
                "document_id": document_id,
                "source": lesson.title,
                "category": "theory",
                "document_type": "lesson",
            },
        )

        logger.info(
            "Indexed lesson %s for course version %s as document %s",
            lesson.id,
            course_version_id,
            document_id,
        )

    except Exception:
        logger.exception(
            "Lesson indexing failed: course_version_id=%s lesson_id=%s",
            course_version_id,
            lesson_id,
        )
        raise
