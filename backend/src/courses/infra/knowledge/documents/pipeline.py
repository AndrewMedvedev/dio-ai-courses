import asyncio

from langchain_core.documents import Document

from src.courses.domain.knowledge.exceptions import InvalidDocumentError

from .conversion import convert_document_to_md_async
from .markdown import split_markdown
from .pdf import pdf_to_markdown


async def document_pipeline(file: bytes, file_extension: str) -> list[Document]:
    """Преобразует файл в Markdown и возвращает структурированные chunks."""
    parts: list[tuple[int, str]] = []
    empty: list[int] = []
    if file_extension.casefold() == ".pdf":
        markdown = await asyncio.to_thread(
            pdf_to_markdown, file, page_parts=parts, empty_pages=empty,
        )
    else:
        markdown = await convert_document_to_md_async(file=file, file_extension=file_extension)
    documents = await asyncio.to_thread(split_markdown, markdown, page_parts=parts)
    if empty and documents:
        documents[0].metadata["warning"] = (
            f"Без извлечённого текста: {len(empty)} стр. Номера: {empty[:12]}"
        )
    if not documents:
        raise InvalidDocumentError("Документ не содержит извлекаемого текста")
    return documents
