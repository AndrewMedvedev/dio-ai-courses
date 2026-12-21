import logging

from src.courses.ai.prompts.documents import (
    CatalogInput,
    DocumentSearchInput,
    OutlineInput,
    ReadBlocksInput,
)
from src.courses.ai.prompts.tools import (
    GET_OUTLINE_DESCRIPTION,
    LIST_DOCUMENTS_DESCRIPTION,
    READ_BLOCKS_DESCRIPTION,
    SEARCH_DOCUMENTS_DESCRIPTION,
)
from src.courses.ai.research.session import ResearchSession
from src.courses.ai.schemas.contexts import Context
from src.courses.ai.tools.helpers.documents import document_reader
from src.llm_service import Runtime, tool

logger = logging.getLogger(__name__)


@tool(
    name="list_documents",
    description=LIST_DOCUMENTS_DESCRIPTION,
)
async def list_documents(runtime: Runtime[Context, object], schema: CatalogInput) -> str:
    async with document_reader(runtime) as documents:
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
    async with document_reader(runtime) as documents:
        return await documents.get_outline(schema.node_ids, schema.depth, schema.continuation)


@tool(
    name="read_blocks",
    description=READ_BLOCKS_DESCRIPTION,
)
async def read_blocks(runtime: Runtime[Context, object], schema: ReadBlocksInput) -> str:
    async with document_reader(runtime) as documents:
        return await documents.read_blocks(schema.node_ids, schema.continuation)


@tool(
    name="search_documents",
    description=SEARCH_DOCUMENTS_DESCRIPTION,
)
async def search_documents(runtime: Runtime[Context, object], schema: DocumentSearchInput) -> str:
    async with document_reader(runtime) as documents:
        result = await documents.search_documents(
            schema.queries,
            schema.node_ids or None,
            schema.continuation,
            scope=schema.scope,
        )
        if isinstance(runtime.state, ResearchSession) and result != documents.INVALID:
            runtime.state.documents_searched = True
        return result
