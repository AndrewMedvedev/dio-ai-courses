import asyncio
import logging
from functools import partial

from ddgs import DDGS

from src.core.others import thread_executor
from src.courses.ai.prompts.sources import BrowsePageInput, PageResult, SearchHit, WebSearchInput
from src.courses.ai.research.session import Evidence, ResearchSession
from src.courses.ai.schemas.contexts import Context
from src.courses.ai.tools.helpers.web import page_fragments
from src.courses.infra.catalog.browser_automation import get_page_text
from src.llm_service import StateRuntime, tool

logger = logging.getLogger(__name__)


@tool(
    name="browse_page",
    description="Открывает WEB-страницу и возвращает текст вместе с URL источника",
)
async def browse_page(
    runtime: StateRuntime[Context, ResearchSession], schema: BrowsePageInput
) -> dict[str, str]:
    page_text = await get_page_text(schema.link)
    if not page_text.startswith("Не получилось открыть страницу "):
        state = runtime.state
        fragments = page_fragments(page_text, state.assigned.values() if state else ())
        if state is not None:
            title = state.titles.get(schema.link, schema.link)
            fragments = [
                state.mark(Evidence(text=part, title=title, url=schema.link)) for part in fragments
            ]
        page_text = "\n\n".join(fragments) or "Содержательных фрагментов не найдено."
    return PageResult(source=schema.link, text=page_text).model_dump()


@tool(
    name="web_search",
    description="""\
    Выполняет поиск в интернете.
    Возвращает список найденных страниц с заголовками, URL и кратким описанием.
    Подходит для получения актуальной информации из интернета.
    Используй этот инструмент экономно.
    """,
)
async def web_search(
    runtime: StateRuntime[Context, ResearchSession],
    schema: WebSearchInput,
) -> list[dict[str, str]]:
    loop = asyncio.get_running_loop()
    results = await loop.run_in_executor(
        thread_executor,
        partial(
            DDGS(timeout=30).text,
            schema.search_query,
            region="ru-ru",
            max_results=10,
        ),
    )
    hits: list[dict[str, str]] = []
    seen: set[str] = set()
    for result in results:
        hit = SearchHit.model_validate(result)
        if hit.href in seen:
            continue
        seen.add(hit.href)
        if runtime.state is not None and hit.title.strip():
            runtime.state.titles[hit.href] = hit.title
        hits.append(hit.model_dump())
    return hits
