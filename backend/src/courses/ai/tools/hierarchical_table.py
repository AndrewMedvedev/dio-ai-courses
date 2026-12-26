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
from src.courses.application.knowledge.document_reader import DocumentReader
from src.llm_service import StateRuntime, tool

logger = logging.getLogger(__name__)


def _document_result(result: str) -> str | dict[str, str]:
    if result == DocumentReader.INVALID:
        return {"error": "invalid_cursor", "message": result}
    return result


@tool(
    name="list_documents",
    description=LIST_DOCUMENTS_DESCRIPTION,
)
async def list_documents(
    runtime: StateRuntime[Context, object], schema: CatalogInput
) -> str | dict[str, str]:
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

        return _document_result(result)


@tool(
    name="get_outline",
    description=GET_OUTLINE_DESCRIPTION,
)
async def get_outline(
    runtime: StateRuntime[Context, object], schema: OutlineInput
) -> str | dict[str, str]:
    async with document_reader(runtime) as documents:
        result = await documents.get_outline(schema.node_ids, schema.depth, schema.continuation)
        return _document_result(result)


@tool(
    name="read_blocks",
    description=READ_BLOCKS_DESCRIPTION,
)
async def read_blocks(
    runtime: StateRuntime[Context, object], schema: ReadBlocksInput
) -> str | dict[str, str]:
    refs = schema.source_refs
    unknown = []
    if isinstance(runtime.state, ResearchSession):
        known_refs = {source.ref for source in runtime.state.evidence.values() if source.ref}
        unknown = [ref for ref in refs if ref not in known_refs]
        refs = [ref for ref in refs if ref in known_refs]
        if not refs:
            return {
                "error": "unknown_source_ref",
                "message": "Скопируй source_ref из search_documents, а не section_id.",
                "unknown_refs": ", ".join(unknown),
            }

    async with document_reader(runtime) as documents:
        result = await documents.read_blocks(refs, schema.continuation)
    if unknown and result != DocumentReader.INVALID:
        result = f"Пропущены неизвестные source_ref: {', '.join(unknown)}.\n{result}"
    return _document_result(result)


@tool(
    name="search_documents",
    description=SEARCH_DOCUMENTS_DESCRIPTION,
)
async def search_documents(
    runtime: StateRuntime[Context, object],
    schema: DocumentSearchInput,
) -> str | dict[str, str]:
    async with document_reader(runtime) as documents:
        result = await documents.search_documents(
            schema.queries,
            schema.node_ids or None,
            schema.continuation,
            scope=schema.scope,
        )
        output = _document_result(result)
        if isinstance(runtime.state, ResearchSession) and isinstance(output, str):
            if not all(query.strip() for query in schema.queries):
                return {"error": "empty_query", "message": output}
            if not schema.node_ids and schema.scope != "titles":
                runtime.state.documents_searched = True
        return output
