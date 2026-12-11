from langchain_core.documents import Document

from src.courses.domain.knowledge.exceptions import InvalidDocumentError

from .conversion import convert_document_to_md_async
from .markdown import split_markdown


async def document_pipeline(file: bytes, file_extension: str) -> list[Document]:
    """Преобразует файл в Markdown и возвращает структурированные chunks."""
    markdown = await convert_document_to_md_async(
        file=file,
        file_extension=file_extension,
    )
    documents = split_markdown(markdown)
    if not documents:
        raise InvalidDocumentError("Документ не содержит извлекаемого текста")
    return documents
