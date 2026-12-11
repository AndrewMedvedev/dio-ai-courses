import contextlib
import re
from dataclasses import dataclass
from uuid import UUID

from langchain_core.documents import Document
from langchain_text_splitters import (
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
)

TEXT_CHUNK_SIZE = 4_000
TEXT_CHUNK_OVERLAP = 400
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

_text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=TEXT_CHUNK_SIZE,
    chunk_overlap=TEXT_CHUNK_OVERLAP,
    separators=["\n\n", "\n", ". ", "! ", "? ", "; ", ", ", " ", ""],
    keep_separator=True,
)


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


def _common_prefix_length(left: list[str], right: list[str]) -> int:
    length = 0
    for left_item, right_item in zip(left, right, strict=False):
        if left_item != right_item:
            break
        length += 1
    return length


def split_markdown(
    md_content: str,
    headers_to_split_on: list[tuple[str, str]] | None = None,
) -> list[Document]:
    cleaned = normalize_markdown(md_content)
    if not cleaned:
        return []

    header_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=headers_to_split_on or DEFAULT_HEADERS,
        strip_headers=True,
    )
    result: list[Document] = []
    previous_chain: list[str] = []
    previous_keys: list[str] = []
    header_order = get_header_order(headers_to_split_on)

    for section_index, section in enumerate(header_splitter.split_text(cleaned)):
        content = section.page_content.strip()
        if not content:
            continue

        heading_chain = get_heading_chain(section, header_order)
        common_length = _common_prefix_length(previous_chain, heading_chain)
        if heading_chain and common_length == len(heading_chain) == len(previous_chain):
            common_length -= 1

        heading_keys = previous_keys[:common_length]
        heading_keys.extend(
            f"{section_index}:{level}" for level in range(common_length, len(heading_chain))
        )
        metadata = dict(section.metadata)
        if heading_keys:
            metadata[HEADING_KEYS_METADATA] = heading_keys

        chunks = _text_splitter.create_documents(
            texts=[content],
            metadatas=[metadata],
        )
        for chunk in chunks:
            if chunk_content := chunk.page_content.strip():
                chunk.page_content = chunk_content
                result.append(chunk)

        previous_chain = heading_chain
        previous_keys = heading_keys

    return result


def has_document_content(markdown: str) -> bool:
    return bool(split_markdown(markdown))
