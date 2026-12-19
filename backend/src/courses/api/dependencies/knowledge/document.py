import asyncio
from uuid import UUID

from langchain_core.documents import Document
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.others import tokens_encoder
from src.courses.application.knowledge.document_tree import build_tree, save_tree
from src.courses.application.knowledge.repos import (
    DocumentRepository,
)
from src.courses.domain.knowledge.entities import (
    Document as EntityDocument,
)

from src.courses.infra.knowledge.documents import (
    get_header_order,
    get_heading_chain,
    get_heading_keys,
)


def _build_tree(docs: list[Document], file_name: str, user_id: UUID) -> list[EntityDocument]:
    header_order = get_header_order()
    chunks = (
        (titles, get_heading_keys(doc, titles), doc.page_content, doc.metadata.get("page"))
        for doc in docs
        for titles in [get_heading_chain(doc, header_order)]
    )
    nodes = build_tree(
        chunks, file_name, user_id,
        lambda text: len(tokens_encoder.encode(text, disallowed_special=())),
    )
    if docs and (warning := docs[0].metadata.get("warning")):
        nodes[0].warning = "; ".join(filter(None, (nodes[0].warning, warning)))
    return nodes


async def create_document(
    repo: DocumentRepository,
    session: AsyncSession,
    docs: list[Document],
    file_name: str,
    user_id: UUID,
) -> EntityDocument:
    nodes = await asyncio.to_thread(_build_tree, docs, file_name, user_id)
    await save_tree(repo, session, nodes)
    return nodes[0]
