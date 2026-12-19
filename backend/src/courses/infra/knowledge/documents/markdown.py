import contextlib
import re
from dataclasses import dataclass
from uuid import UUID

from langchain_core.documents import Document
TEXT_CHUNK_SIZE = 4_000
TEXT_CHUNK_OVERLAP = 0
HEADING_KEYS_METADATA = "_heading_keys"

DEFAULT_HEADERS: list[tuple[str, str]] = [
    ("#", "H1"),
    ("##", "H2"),
    ("###", "H3"),
    ("####", "H4"),
    ("#####", "H5"),
    ("######", "H6"),
]

_MEDIA_PATTERN = re.compile(r"!\[(.*?)\]\(media://([0-9a-fA-F-]+)\)")
_DATA_IMAGE_PATTERN = re.compile(
    r"!\[(?P<alt>[^\]]*)\]\(data:image/[^)]*\)",
    re.IGNORECASE,
)
_CODE_OR_COMMENT_RE = re.compile(
    r"(?P<block>^[ \t]{0,3}(?P<fence>(?P<fence_char>`|~)(?P=fence_char){2,})[^\n]*\n.*?"
    r"(?:^[ \t]{0,3}(?P=fence)(?P=fence_char)*[ \t]*(?:\r?\n|$)|\Z))"
    r"|(?P<inline>(?<!`)(?P<ticks>`+)(?!`)"
    r"(?:(?!\r?\n[ \t]*\r?\n|^[ \t]{0,3}(?:`{3,}|~{3,})).)*?"
    r"(?<!`)(?P=ticks)(?!`))"
    r"|(?P<comment><!--.*?(?:-->|\Z))",
    re.MULTILINE | re.DOTALL,
)
_EXCESSIVE_BLANK_LINES_RE = re.compile(r"\n{3,}")
_TRAILING_WHITESPACE_RE = re.compile(r"[ \t]+$", re.MULTILINE)

@dataclass(frozen=True, slots=True, kw_only=True)
class MediaChunk:
    attachment_id: UUID
    start_char: int
    end_char: int
    alt_text: str | None = None


def extract_media(md_content: str) -> list[MediaChunk]:
    chunks: list[MediaChunk] = []
    for match in _MEDIA_PATTERN.finditer(md_content):
        alt_text, raw_attachment_id = match.groups()
        with contextlib.suppress(ValueError):
            chunks.append(
                MediaChunk(
                    attachment_id=UUID(raw_attachment_id),
                    alt_text=alt_text.strip() or None,
                    start_char=match.start(),
                    end_char=match.end(),
                )
            )
    return chunks


def remove_media_syntax(md_content: str, chunks: list[MediaChunk]) -> str:
    if not chunks:
        return md_content

    parts: list[str] = []
    cursor = 0
    for chunk in sorted(chunks, key=lambda item: item.start_char):
        start = max(chunk.start_char, cursor)
        if start >= chunk.end_char:
            continue
        parts.extend((md_content[cursor:start], chunk.alt_text or ""))
        cursor = chunk.end_char
    parts.append(md_content[cursor:])
    return "".join(parts)


def normalize_markdown(md_content: str) -> str:
    normalized = md_content.replace("\r\n", "\n").replace("\r", "\n")
    normalized = _CODE_OR_COMMENT_RE.sub(
        lambda match: "" if match.group("comment") else match.group(0),
        normalized,
    )
    normalized = remove_media_syntax(normalized, extract_media(normalized))
    normalized = _DATA_IMAGE_PATTERN.sub(
        lambda match: match.group("alt").strip(),
        normalized,
    )
    normalized = _TRAILING_WHITESPACE_RE.sub("", normalized)
    normalized = _EXCESSIVE_BLANK_LINES_RE.sub("\n\n", normalized)
    return normalized.strip()


def get_header_order(
    headers_to_split_on: list[tuple[str, str]] | None = None,
) -> list[str]:
    return [name for _, name in (headers_to_split_on or DEFAULT_HEADERS)]


def get_heading_chain(document: Document, header_order: list[str]) -> list[str]:
    chain: list[str] = []
    for metadata_name in header_order:
        raw_title = document.metadata.get(metadata_name)
        if isinstance(raw_title, str) and (title := raw_title.strip()):
            chain.append(title)
    return chain


def get_heading_keys(document: Document, heading_chain: list[str]) -> list[str]:
    raw_keys = document.metadata.get(HEADING_KEYS_METADATA)
    if (
        isinstance(raw_keys, list)
        and len(raw_keys) == len(heading_chain)
        and all(isinstance(key, str) for key in raw_keys)
    ):
        return raw_keys
    return heading_chain


def _chunks(block: str):
    # Keep whole blocks when possible. Split oversized tables/lists at row boundaries.
    while len(block) > TEXT_CHUNK_SIZE:
        end = block.rfind("\n", 0, TEXT_CHUNK_SIZE)
        if end < 0:
            end = block.rfind(" ", 0, TEXT_CHUNK_SIZE)
        end = end + 1 if end >= 0 else TEXT_CHUNK_SIZE
        yield block[:end]
        block = block[end:]
    if block:
        yield block


def split_markdown(
    md_content: str,
    headers_to_split_on: list[tuple[str, str]] | None = None,
    *,
    page_parts: list[tuple[int, str]] | None = None,
) -> list[Document]:
    headers = dict(headers_to_split_on or DEFAULT_HEADERS)
    pages: dict[int | None, list[str]] = {}
    for number, part in page_parts or []:
        pages.setdefault(number, []).append(part)
    if not pages:
        pages[None] = [md_content]
    result: list[Document] = []
    chain: list[tuple[int, str, str, str]] = []
    sequence = 0
    for page, parts in pages.items():
        text = normalize_markdown("\n\n".join(parts))
        pending = ""
        block: list[str] = []
        fence = ""

        def emit() -> None:
            nonlocal pending
            if not pending.strip():
                pending = ""
                return
            metadata = {name: title for _, name, title, _ in chain}
            metadata[HEADING_KEYS_METADATA] = [key for _, _, _, key in chain]
            metadata["page"] = page
            for piece in _chunks(pending):
                result.append(Document(page_content=piece, metadata=metadata.copy()))
            pending = ""

        def flush() -> None:
            nonlocal pending
            value = "".join(block)
            if len(pending) + len(value) > TEXT_CHUNK_SIZE:
                emit()
            pending += value
            block.clear()

        for line in text.splitlines(keepends=True):
            stripped = line.strip()
            if fence:
                block.append(line)
                if stripped == fence or (
                    fence != "$$" and len(stripped) >= len(fence) and set(stripped) == {fence[0]}
                ):
                    fence = ""
                    flush()
                continue
            marker = re.match(r"^\s*(`{3,}|~{3,}|\$\$)", line)
            if marker:
                flush()
                fence = marker[1]
                block.append(line)
                if fence == "$$" and len(stripped) > 2 and stripped.endswith("$$"):
                    fence = ""
                    flush()
                continue
            key, _, title = stripped.partition(" ")
            if key in headers and title.strip():
                flush()
                emit()
                sequence += 1
                while chain and chain[-1][0] >= len(key):
                    chain.pop()
                chain.append((len(key), headers[key], title.strip(), str(sequence)))
                continue
            block.append(line)
            if not stripped:
                flush()
        flush()
        emit()
        if page is not None and result and result[-1].metadata["page"] == page:
            result[-1].page_content += "\n\n"

    if result and not sequence and len(md_content) > 12000:
        size = 0
        part = 0
        for doc in result:
            if not part or size + len(doc.page_content) > 12000:
                part += 1
                size = 0
            doc.metadata[next(iter(headers.values()))] = f"Часть {part} (авто)"
            doc.metadata[HEADING_KEYS_METADATA] = [f"auto:{part}"]
            size += len(doc.page_content)
    return result


def has_document_content(markdown: str) -> bool:
    return bool(split_markdown(markdown))
