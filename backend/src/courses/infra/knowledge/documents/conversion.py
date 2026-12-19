import asyncio
import io
import re

from markitdown import (
    FileConversionException,
    MarkItDown,
    MissingDependencyException,
    UnsupportedFormatException,
)

from src.core.others import thread_executor
from src.courses.domain.knowledge.exceptions import InvalidDocumentError

from .pdf import pdf_to_markdown

_MARKDOWN_HEADING_RE = re.compile(r"^#{1,6}\s+\S", re.MULTILINE)
_STANDALONE_BOLD_RE = re.compile(r"^\s*\*\*(?P<title>[^*\n]+)\*\*\s*$", re.MULTILINE)
_IMPORTANT_LINE_RE = re.compile(r"^\s*(?P<title>Важно\s*!+)\s*$", re.MULTILINE | re.IGNORECASE)
_MAX_FALLBACK_TITLE_LENGTH = 200


def _add_docx_fallback_structure(markdown: str) -> str:
    """Добавляет минимальную структуру DOCX без Word Heading styles."""
    if _MARKDOWN_HEADING_RE.search(markdown):
        return markdown

    lines = markdown.splitlines()
    first_content_index = next(
        (index for index, line in enumerate(lines) if line.strip()),
        None,
    )
    if first_content_index is not None:
        title = lines[first_content_index].strip()
        if len(title) <= _MAX_FALLBACK_TITLE_LENGTH:
            lines[first_content_index] = f"# {title}"

    structured = "\n".join(lines)
    structured = _STANDALONE_BOLD_RE.sub(
        lambda match: f"## {match.group('title').strip()}",
        structured,
    )
    return _IMPORTANT_LINE_RE.sub(
        lambda match: f"## {match.group('title').strip()}",
        structured,
    )


def convert_document_to_md(file: bytes, file_extension: str) -> str:
    """Преобразует поддерживаемый документ в Markdown."""
    extension = file_extension.casefold()
    if extension == ".pdf":
        return pdf_to_markdown(file)
    try:
        result = MarkItDown().convert_stream(
            io.BytesIO(file),
            file_extension=extension,
        )
    except FileConversionException as exc:
        for attempt in exc.attempts or []:
            if attempt.exc_info and isinstance(
                attempt.exc_info[1],
                MissingDependencyException,
            ):
                raise attempt.exc_info[1] from exc
        raise InvalidDocumentError("Не удалось преобразовать документ в Markdown") from exc
    except UnsupportedFormatException as exc:
        raise InvalidDocumentError("Формат документа не поддерживается") from exc
    else:
        markdown = result.markdown
        if extension == ".docx":
            return _add_docx_fallback_structure(markdown)
        return markdown


async def convert_document_to_md_async(file: bytes, file_extension: str) -> str:
    """Преобразует документ вне event loop."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(
        thread_executor,
        convert_document_to_md,
        file,
        file_extension,
    )
