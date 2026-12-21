from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

from src.core.database import session_factory
from src.courses.ai.schemas.contexts import GenerationContext, GenerationToolState
from src.courses.domain.generation.entities import GenerationSession
from src.courses.domain.generation.enums import GenerationStatus
from src.courses.infra.generation.database.repos.generation_session import (
    SqlGenerationSessionRepository,
)
from src.llm_service import Runtime


@asynccontextmanager
async def enqueue_generation(
    runtime: Runtime[GenerationContext, GenerationToolState],
    prefix: str,
) -> AsyncIterator[str]:
    if runtime.state is None:
        raise RuntimeError("Не задано состояние запуска генерации")
    task_id = f"{prefix}:{uuid4()}"
    async with session_factory() as session:
        await SqlGenerationSessionRepository(session).create(
            GenerationSession(creator_id=runtime.context.user_id, generation_key=task_id)
        )
        await session.commit()

    try:
        yield task_id
    except Exception:
        async with session_factory() as session:
            await SqlGenerationSessionRepository(session).transition(
                task_id,
                from_statuses={GenerationStatus.PENDING},
                to_status=GenerationStatus.FAILED,
            )
            await session.commit()
        raise

    runtime.state.task_id = task_id
