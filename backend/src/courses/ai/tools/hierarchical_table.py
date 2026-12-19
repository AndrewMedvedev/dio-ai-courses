from typing import Annotated

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from pydantic import BaseModel, Field

from src.core.database import session_factory
from src.courses.ai.schemas.contexts import Context
from src.courses.application.knowledge.document_reader import DocumentReader, ReadMode
from src.courses.infra.knowledge.database.repos.document import SqlDocumentRepository
from src.llm_service import Runtime, tool

logger = logging.getLogger(__name__)
NodeRef = Annotated[str, Field(pattern=r"^[0-9a-f]{12}(:[0-9]{1,10})?$")]


class CatalogInput(BaseModel):
    cursor: str = Field(
        default="start",
        max_length=48,
        description=(
            "Для первого запроса передай start. Для продолжения скопируй next_cursor из ответа."
        ),
    )

    @property
    def continuation(self) -> str | None:
        return None if self.cursor == "start" else self.cursor


class OutlineInput(CatalogInput):
    node_ids: list[NodeRef] = Field(
        min_length=1,
        max_length=10,
        description=(
            "Только реальные ID из list_documents или get_outline. Не придумывай идентификаторы."
        ),
    )

    depth: int = Field(
        default=0,
        ge=0,
        le=6,
        description="0 — автоматическая глубина, 1–6 — заданная глубина.",
    )


class ReadSectionsInput(CatalogInput):
    node_ids: list[NodeRef] = Field(min_length=1, max_length=15)
    mode: ReadMode = Field(
        default="balanced", description="preview — обзор, balanced — поровну, sequential — подряд"
    )
    recursive: bool = Field(default=True, description="Включать подразделы")


class SearchInput(CatalogInput):
    query: str = Field(
        min_length=1,
        max_length=160,
    )

    node_ids: list[NodeRef] = Field(
        default_factory=list,
        max_length=10,
        description=(
            "Пустой список — поиск по всем доступным документам. "
            "Иначе передай реальные ID выбранных документов."
        ),
    )


@asynccontextmanager
async def _reader(runtime: Runtime[Context, object]) -> AsyncIterator[DocumentReader]:
    async with session_factory() as session:
        repo = SqlDocumentRepository(session)
        yield DocumentReader(repo, runtime.context.user_id)  # pyright: ignore[reportArgumentType]


@tool(
    name="list_documents",
    description=(
        "Каталог документов пользователя: [id] название · токены · темы или начало текста. "
        "Не запрашивай повторно известный каталог. Для продолжения передай next_cursor."
    ),
)
async def list_documents(runtime: Runtime[Context, object], schema: CatalogInput) -> str:
    async with _reader(runtime) as documents:
        result = await documents.list_documents(schema.continuation)
        logger.info(
            "list_documents: cursor=%r, result_length=%d, has_next=%s, empty=%s, invalid=%s",
            schema.cursor,
            len(result),
            "next_cursor=" in result,
            result == documents.EMPTY,
            result == documents.INVALID,
        )

        return result


@tool(
    name="get_outline",
    description=(
        "Оглавление нескольких документов или веток без текста. [id] заголовок · токены ветки, "
        "+ есть подразделы, * есть собственный текст. Для продолжения сохрани параметры."
    ),
)
async def get_outline(runtime: Runtime[Context, object], schema: OutlineInput) -> str:
    async with _reader(runtime) as documents:
        return await documents.get_outline(schema.node_ids, schema.depth, schema.continuation)


@tool(
    name="read_sections",
    description=(
        "Принимает ID разделов и текстовых блоков. preview — ориентиры, не доказательства. "
        "balanced — текст с отдельным next_cursor для каждой ветки. Для продолжения balanced "
        "передай ID одной ветки и её курсор, sequential — исходный список. Сохрани recursive."
    ),
)
async def read_sections(
    runtime: Runtime[Context, object], schema: ReadSectionsInput
) -> str:
    async with _reader(runtime) as documents:
        return await documents.read_sections(
            schema.node_ids,
            schema.recursive,
            schema.continuation,
            schema.mode,
        )


@tool(
    name="search_documents",
    description=(
        "Поиск слов по исходным заголовкам и тексту. node_ids=[] — все доступные документы, "
        "иначе только выбранные ветки. Чтобы читать с найденного блока, передай read_cursor "
        "как cursor в read_sections с одним указанным ID и recursive=true."
    ),
)
async def search_documents(runtime: Runtime[Context, object], schema: SearchInput) -> str:
    async with _reader(runtime) as documents:
        return await documents.search_documents(
            schema.query,
            schema.node_ids or None,
            schema.continuation,
        )
