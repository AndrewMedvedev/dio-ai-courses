from typing import Annotated

import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from pydantic import BaseModel, Field

from src.core.database import session_factory
from src.courses.ai.prompts.tools import (
    GET_OUTLINE_DESCRIPTION,
    LIST_DOCUMENTS_DESCRIPTION,
    READ_BLOCKS_DESCRIPTION,
    SEARCH_DOCUMENTS_DESCRIPTION,
)
from src.courses.ai.schemas.contexts import Context
from src.courses.application.knowledge.document_reader import DocumentReader
from src.courses.application.knowledge.repos.document import SearchScope
from src.courses.infra.knowledge.database.repos.document import SqlDocumentRepository
from src.llm_service import Runtime, tool

logger = logging.getLogger(__name__)
NODE_PATTERN = r"^[0-9a-f]{12}(:[0-9]{1,10})?$"
BLOCK_PATTERN = r"^[0-9a-f]{12}:[0-9]{1,10}$"
NodeRef = Annotated[str, Field(pattern=NODE_PATTERN)]


class CatalogInput(BaseModel):
    cursor: str = Field(
        default="start",
        max_length=48,
        description="start — первая страница, next_cursor из ответа — следующая.",
    )

    @property
    def continuation(self) -> str | None:
        return None if self.cursor == "start" else self.cursor


class OutlineInput(CatalogInput):
    node_ids: list[NodeRef] = Field(
        min_length=1,
        max_length=10,
        description="ID документов или разделов, для которых нужно оглавление.",
    )

    depth: int = Field(
        default=1,
        ge=1,
        le=6,
        description="Число уровней подразделов, обычно 1.",
    )


class ReadBlocksInput(CatalogInput):
    node_ids: list[str] = Field(
        min_length=1,
        max_length=15,
        json_schema_extra={"items": {"type": "string", "pattern": BLOCK_PATTERN}},
        description="Только source_ref текстовых блоков из поиска, не ID документов.",
    )


class SearchInput(CatalogInput):
    scope: SearchScope = Field(
        default="all", description="all — всё, titles — заголовки, content — текстовые блоки"
    )
    queries: list[Annotated[str, Field(min_length=1, max_length=160)]] = Field(
        min_length=1,
        max_length=5,
        description="Независимые темы: по одному термину или короткой фразе на элемент.",
    )

    node_ids: list[NodeRef] = Field(
        default_factory=list,
        max_length=10,
        description="ID документов или разделов для поиска. [] — вся библиотека.",
    )


@asynccontextmanager
async def _reader(runtime: Runtime[Context, object]) -> AsyncIterator[DocumentReader]:
    async with session_factory() as session:
        repo = SqlDocumentRepository(session)
        yield DocumentReader(repo, runtime.context.user_id)  # pyright: ignore[reportArgumentType]


@tool(
    name="list_documents",
    description=LIST_DOCUMENTS_DESCRIPTION,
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
    description=GET_OUTLINE_DESCRIPTION,
)
async def get_outline(runtime: Runtime[Context, object], schema: OutlineInput) -> str:
    async with _reader(runtime) as documents:
        return await documents.get_outline(schema.node_ids, schema.depth, schema.continuation)


@tool(
    name="read_blocks",
    description=READ_BLOCKS_DESCRIPTION,
)
async def read_blocks(runtime: Runtime[Context, object], schema: ReadBlocksInput) -> str:
    refs = []
    invalid = []
    for i, ref in enumerate(schema.node_ids):
        if re.fullmatch(BLOCK_PATTERN, ref):
            refs.append(ref)
        else:
            invalid.append(i)
    warning = ""
    if invalid:
        warning = (
            f"invalid_arguments: пропущены индексы node_ids {invalid}. "
            "Копируй ID из выдачи, не из имени файла.\n"
        )
        if not refs:
            return warning
    async with _reader(runtime) as documents:
        result = await documents.read_blocks(
            refs,
            schema.continuation,
        )
        return warning + result


@tool(
    name="search_documents",
    description=SEARCH_DOCUMENTS_DESCRIPTION,
)
async def search_documents(runtime: Runtime[Context, object], schema: SearchInput) -> str:
    async with _reader(runtime) as documents:
        return await documents.search_documents(
            schema.queries,
            schema.node_ids or None,
            schema.continuation,
            scope=schema.scope,
        )
