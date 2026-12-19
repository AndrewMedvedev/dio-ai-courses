from typing import Any

import math
import re
from collections import Counter
from dataclasses import dataclass
from io import BytesIO
from statistics import median

import pdfplumber

from src.courses.domain.knowledge.exceptions import InvalidDocumentError

_HEADING_NUMBER_RE = re.compile(
    r"^(?:(?:глава|раздел|часть)\s+[\dIVXLCDM]+|\d+(?:\.\d+){0,5}\.?)"
    r"(?:\s+|$)",
    re.IGNORECASE,
)
_PAGE_NUMBER_RE = re.compile(r"^(?:стр(?:аница)?\.?\s*)?\d+(?:\s*/\s*\d+)?$", re.IGNORECASE)
_TOC_LINE_RE = re.compile(r"^.+?\.{3,}\s*\d+\s*$")
_SPACE_RE = re.compile(r"\s+")

_MIN_PAGES_FOR_REPEATED_MARGINS = 2
_MIN_REPEATED_MARGIN_PAGES = 2
_LARGE_FONT_DELTA = 4
_MEDIUM_FONT_DELTA = 2
_MAX_HEADING_LENGTH = 240
_MAX_LARGE_HEADING_LENGTH = 160
_MAX_BOLD_HEADING_LENGTH = 120
_MAX_UNDOTTED_SECTION_NUMBER = 99


@dataclass(frozen=True, slots=True, kw_only=True)
class PdfLine:
    text: str
    page_number: int
    x0: float
    top: float
    x1: float
    bottom: float
    page_width: float
    page_height: float
    font_size: float
    is_bold: bool
    gap_before: float | None = None

    @property
    def is_header_area(self) -> bool:
        return self.top <= self.page_height * 0.1

    @property
    def is_footer_area(self) -> bool:
        return self.bottom >= self.page_height * 0.9


def _normalize_text(value: str) -> str:
    return _SPACE_RE.sub(" ", value).strip()


def _word_top(word: dict[str, Any]) -> float:
    return float(word.get("top", 0.0))


def _group_words_into_lines(
    words: list[dict[str, Any]],
    *,
    page_number: int,
    page_width: float,
    page_height: float,
    tolerance: float = 2.5,
) -> list[PdfLine]:
    if not words:
        return []

    ordered_words = sorted(words, key=lambda word: (_word_top(word), float(word["x0"])))
    groups: list[list[dict[str, Any]]] = []

    for word in ordered_words:
        top = _word_top(word)
        if not groups:
            groups.append([word])
            continue

        current_top = median(_word_top(item) for item in groups[-1])
        if abs(top - current_top) <= tolerance:
            groups[-1].append(word)
        else:
            groups.append([word])

    lines: list[PdfLine] = []
    previous_bottom: float | None = None

    for group in groups:
        group.sort(key=lambda word: float(word["x0"]))
        text = _normalize_text(" ".join(str(word.get("text", "")) for word in group))
        if not text:
            continue

        top = min(float(word["top"]) for word in group)
        bottom = max(float(word["bottom"]) for word in group)
        sizes = [float(word.get("size") or 0.0) for word in group]
        font_names = [str(word.get("fontname") or "").casefold() for word in group]

        lines.append(
            PdfLine(
                text=text,
                page_number=page_number,
                x0=min(float(word["x0"]) for word in group),
                top=top,
                x1=max(float(word["x1"]) for word in group),
                bottom=bottom,
                page_width=page_width,
                page_height=page_height,
                font_size=max(sizes, default=0.0),
                is_bold=any("bold" in name or "demi" in name for name in font_names),
                gap_before=None if previous_bottom is None else max(0.0, top - previous_bottom),
            )
        )
        previous_bottom = bottom

    return lines


def extract_pdf_lines(file: bytes, empty_pages: list[int] | None = None) -> list[PdfLine]:
    """Извлекает строки PDF вместе с координатами и параметрами шрифта."""
    try:
        with pdfplumber.open(BytesIO(file)) as pdf:
            lines: list[PdfLine] = []
            for page_number, page in enumerate(pdf.pages, start=1):
                words = page.extract_words(
                    extra_attrs=["fontname", "size"],
                    keep_blank_chars=False,
                    use_text_flow=False,
                )
                if not words and empty_pages is not None:
                    empty_pages.append(page_number)
                lines.extend(
                    _group_words_into_lines(
                        words,
                        page_number=page_number,
                        page_width=float(page.width),
                        page_height=float(page.height),
                    )
                )
    except Exception as exc:
        raise InvalidDocumentError("Не удалось извлечь структуру PDF") from exc

    if not lines:
        raise InvalidDocumentError(
            "PDF не содержит извлекаемого текста; возможно, документ требует OCR"
        )

    return lines


def _remove_repeated_marginal_lines(lines: list[PdfLine]) -> list[PdfLine]:
    pages_count = max((line.page_number for line in lines), default=0)
    if pages_count < _MIN_PAGES_FOR_REPEATED_MARGINS:
        return [line for line in lines if not _PAGE_NUMBER_RE.fullmatch(line.text)]

    occurrences: dict[str, set[int]] = {}
    for line in lines:
        if not (line.is_header_area or line.is_footer_area):
            continue
        normalized = line.text.casefold()
        occurrences.setdefault(normalized, set()).add(line.page_number)

    threshold = max(
        _MIN_REPEATED_MARGIN_PAGES,
        math.ceil(pages_count * 0.5),
    )
    repeated = {text for text, pages in occurrences.items() if len(pages) >= threshold}

    return [
        line
        for line in lines
        if not _PAGE_NUMBER_RE.fullmatch(line.text)
        and not ((line.is_header_area or line.is_footer_area) and line.text.casefold() in repeated)
    ]


def _detect_body_font_size(lines: list[PdfLine]) -> float:
    weights: Counter[float] = Counter()
    for line in lines:
        if line.is_header_area or line.is_footer_area:
            continue
        weights[round(line.font_size, 1)] += len(line.text)

    if not weights:
        return 12.0
    return weights.most_common(1)[0][0]


def _numbered_heading_level(text: str) -> int | None:
    lowered = text.casefold()
    if lowered.startswith(("глава ", "раздел ", "часть ")):
        return 1

    match = re.match(r"^(\d+(?:\.\d+){0,5})\.?(?:\s+|$)", text)
    if match is None:
        return None

    number = match.group(1)
    if "." not in number and int(number) > _MAX_UNDOTTED_SECTION_NUMBER:
        return None
    return min(number.count(".") + 1, 6)


def _is_heading(line: PdfLine, body_font_size: float) -> bool:
    text = line.text
    if not text or len(text) > _MAX_HEADING_LENGTH or _TOC_LINE_RE.fullmatch(text):
        return False

    numbered = _HEADING_NUMBER_RE.match(text) is not None
    larger_font = line.font_size >= body_font_size + 0.8
    separated = line.gap_before is not None and line.gap_before >= body_font_size * 0.65

    if larger_font and line.is_bold and len(text) <= _MAX_LARGE_HEADING_LENGTH:
        return True
    if numbered and (line.is_bold or larger_font or separated):
        return True
    return line.is_bold and separated and len(text) <= _MAX_BOLD_HEADING_LENGTH


def _heading_level(
    line: PdfLine,
    body_font_size: float,
    current_section_level: int,
) -> int | None:
    if not _is_heading(line, body_font_size):
        return None

    numbered_level = _numbered_heading_level(line.text)
    if numbered_level is not None:
        return numbered_level

    if current_section_level:
        return min(current_section_level + 1, 6)

    font_delta = line.font_size - body_font_size
    if font_delta >= _LARGE_FONT_DELTA:
        return 1
    if font_delta >= _MEDIUM_FONT_DELTA:
        return 2
    return 3


def _append_body_line(paragraph: str, text: str) -> str:
    if not paragraph:
        return text
    if paragraph.endswith("-") and text[:1].islower():
        return f"{paragraph[:-1]}{text}"
    return f"{paragraph} {text}"


def pdf_to_markdown(
    file: bytes, *, page_parts: list[tuple[int, str]] | None = None,
    empty_pages: list[int] | None = None,
) -> str:
    """Преобразует PDF layout в Markdown с восстановленными заголовками."""
    lines = _remove_repeated_marginal_lines(extract_pdf_lines(file, empty_pages))
    body_font_size = _detect_body_font_size(lines)

    parts: list[str] = []
    paragraph = ""
    previous_line: PdfLine | None = None
    current_section_level = 0
    has_level_one_heading = False

    def flush_paragraph() -> None:
        nonlocal paragraph
        if paragraph:
            if page_parts is not None and previous_line is not None:
                page_parts.append((previous_line.page_number, paragraph))
            parts.append(paragraph)
            paragraph = ""

    for line in lines:
        if _TOC_LINE_RE.fullmatch(line.text):
            continue

        level = _heading_level(
            line,
            body_font_size,
            current_section_level,
        )
        if level is not None:
            numbered_level = _numbered_heading_level(line.text)
            if level == 1 and has_level_one_heading and numbered_level is None:
                level = 2
            flush_paragraph()
            parts.append(f"{'#' * level} {line.text}")
            if page_parts is not None:
                page_parts.append((line.page_number, parts[-1]))
            has_level_one_heading = has_level_one_heading or level == 1
            if numbered_level is not None:
                current_section_level = level
            previous_line = line
            continue

        page_changed = previous_line is not None and line.page_number != previous_line.page_number
        large_gap = line.gap_before is not None and line.gap_before >= body_font_size * 0.9
        if paragraph and (page_changed or large_gap):
            flush_paragraph()

        paragraph = _append_body_line(paragraph, line.text)
        previous_line = line

    flush_paragraph()
    return "\n\n".join(parts).strip()
