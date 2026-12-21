import json
import re

from src.core.others import tokens_encoder

RECALL_TOOL = "recall_memory"
LINK_LINE = re.compile(r"\s*(?:[-*+]\s+)?!?\[([^\]\n]*)\]\([^)\n]*\)\s*")
HEADING = re.compile(r"(?m)(?=^#{1,6} )")


def count_tokens(messages: list[dict]) -> int:
    text = json.dumps(messages, ensure_ascii=False, default=str, separators=(",", ":"))
    return len(tokens_encoder.encode(text, disallowed_special=()))


def assistant_text(content: object) -> str:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts = []
    for part in content:
        if not isinstance(part, dict) or part.get("type") != "output_text":
            return ""
        text = part.get("text")
        if not isinstance(text, str):
            return ""
        parts.append(text)
    return "\n".join(parts)


def terms(text: str) -> set[str]:
    return set(re.findall(r"\b\w{3,5}", text.casefold()))


def _without_navigation(text: str, words: set[str]) -> str:
    lines = []
    for line in text.splitlines(keepends=True):
        link = LINK_LINE.fullmatch(line)
        if not link or words.intersection(terms(link[1])):
            lines.append(line)
    return "".join(lines)


def _excerpt(text: str, words: set[str], memory_id: str, *, recall: bool) -> str:
    if not words or "```" in text or not HEADING.search(text):
        return text
    body = text if recall else _without_navigation(text, words)
    sections = HEADING.split(body)
    matches = {i for i, section in enumerate(sections) if words.intersection(terms(section))}
    if not matches:
        return text

    # Соседние разделы могут содержать предусловия и исключения.
    selected = []
    for i, section in enumerate(sections):
        if i in matches or i - 1 in matches or i + 1 in matches:
            selected.append(section)
        elif selected and selected[-1] != "\n…\n":
            selected.append("\n…\n")
    excerpt = "".join(selected)
    if excerpt == text:
        return text
    view = f"Выдержки. Полный оригинал: {RECALL_TOOL}({memory_id}).\n{excerpt}"
    return view if len(view) < len(text) else text


def document_view(
    output: str, words: set[str], memory_id: str, *, recall: bool = False
) -> str | None:
    """None — служебный или некорректный результат, его нельзя сокращать и объединять."""
    if not output.lstrip().startswith("{"):
        return _excerpt(output, words, memory_id, recall=recall)
    try:
        data = json.loads(output)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or "error" in data:
        return None

    result = data.copy()
    for key, value in data.items():
        if isinstance(value, str):
            result[key] = _excerpt(value, words, memory_id, recall=recall)
    if result == data:
        return output
    view = json.dumps(result, ensure_ascii=False)
    return view if len(view) < len(output) else output
