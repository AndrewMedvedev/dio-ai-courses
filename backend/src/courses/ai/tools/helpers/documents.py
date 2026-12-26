from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from src.core.database import session_factory
from src.courses.ai.research.session import ResearchSession
from src.courses.ai.schemas.contexts import Context
from src.courses.application.knowledge.document_reader import DocumentReader
from src.courses.infra.knowledge.database.repos.document import SqlDocumentRepository
from src.llm_service import StateRuntime


@asynccontextmanager
async def document_reader(runtime: StateRuntime[Context, object]) -> AsyncIterator[DocumentReader]:
    async with session_factory() as session:
        repo = SqlDocumentRepository(session)
        state = runtime.state if isinstance(runtime.state, ResearchSession) else None
        yield DocumentReader(
            repo,  # pyright: ignore[reportArgumentType]
            owner_id=runtime.context.user_id,
            seen=state.seen if state is not None else set(),
            mark_evidence=state.mark_document if state is not None else None,
            navigation=state.navigation if state is not None else {},
        )
