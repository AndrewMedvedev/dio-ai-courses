import logging
from collections.abc import Iterable

from src.courses.ai.prompts.generation.research import ResearchFact
from src.courses.ai.prompts.sources import KnowledgeSearchInput
from src.courses.ai.research.session import Evidence, ResearchSession
from src.courses.ai.schemas.contexts import CourseContext
from src.courses.application.knowledge.indexing import index_web_research
from src.courses.infra.knowledge.vector import get_vector_repo
from src.llm_service import StateRuntime, tool

logger = logging.getLogger(__name__)
_MAX_QUOTES = 5


async def save_web_facts(context: CourseContext, facts: Iterable[ResearchFact]) -> None:
    for fact in facts:
        if not fact.source_url:
            continue
        try:
            await index_web_research(
                get_vector_repo(),
                course_version_id=context.course_version_id,
                claim=fact.claim,
                evidence=fact.evidence,
                source_title=fact.source_title,
                source_organization=fact.source_organization,
                source_url=fact.source_url,
                date_publication=fact.date_publication,
                quality_score=None,
            )
        except Exception:
            logger.exception("Failed to index verified fact from %s", fact.source_url)


@tool(name="knowledge_search", description="Поиск проверенных веб-цитат версии курса")
async def knowledge_search(
    runtime: StateRuntime[CourseContext, ResearchSession],
    schema: KnowledgeSearchInput,
) -> str | dict[str, str]:
    state = runtime.state
    if state is not None and not state.documents_searched:
        return "Сначала проверь документы преподавателя."
    filters = {
        "course_version_id": str(runtime.context.course_version_id),
        "category": "web_research",
        "quote_verified": True,
    }
    try:
        hits = await get_vector_repo().search(
            query=schema.search_query, metadata_filters=filters, limit=15
        )
    except Exception as exc:
        logger.exception("Knowledge search failed")
        return {
            "error": "knowledge_search_failed",
            "type": type(exc).__name__,
            "message": (
                "Не удалось выполнить поиск по сохранённым материалам. "
                "Это не означает, что сведений нет."
            ),
        }

    seen = set()
    if state is not None:
        seen.update((s.url, " ".join(s.text.split())) for s in state.evidence.values() if s.url)
        seen.update(
            (f.source_url, " ".join(f.evidence.split()))
            for f in state.facts.values()
            if f.source_url
        )
    lines: list[str] = []
    for hit in hits:
        payload = hit.payload
        url = payload.get("source_url")
        quote = payload.get("evidence")
        if (
            not isinstance(url, str)
            or not url.startswith(("https://", "http://"))
            or not isinstance(quote, str)
            or not quote.strip()
            or payload.get("category") != "web_research"
            or payload.get("document_type") == "lesson"
            or payload.get("quote_verified") is not True
        ):
            continue
        key = (url, " ".join(quote.split()))
        if key in seen:
            continue
        seen.add(key)
        title = payload.get("source_title") or url
        if state is not None:
            quote = state.mark(Evidence(text=quote, title=title, url=url))
        date = payload.get("date_publication") or ""
        lines.append(f"{title} {date}\n{url}\n{quote}")
        if len(lines) == _MAX_QUOTES:
            break
    if not hits:
        return "Сохранённых веб-цитат по запросу нет."
    return "\n\n".join(lines) or "Все найденные цитаты уже показаны или непригодны."
