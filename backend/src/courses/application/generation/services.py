from ddf.application.exceptions import NotFoundError

from src.courses.domain.generation.entities import GenerationSession

from .repos import GenerationSessionRepository


async def require_generation_session(
    repo: GenerationSessionRepository, generation_key: str
) -> GenerationSession:
    session = await repo.read_with_generation_key(generation_key)
    if session is None:
        raise NotFoundError("Generation session not found")
    return session
