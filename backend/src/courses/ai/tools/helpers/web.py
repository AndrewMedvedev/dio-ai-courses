import re
from collections.abc import Iterable

from src.courses.application.knowledge.document_search import extract_excerpt


def page_fragments(text: str, questions: Iterable[str], limit: int = 8) -> list[str]:
    """Выбираем абзацы по пересечению с вопросами, сохраняя порядок страницы."""
    queries = list(questions)
    terms = set(re.findall(r"\w+", " ".join(queries).casefold()))
    paragraphs = list(dict.fromkeys(p.strip() for p in text.split("\n\n") if p.strip()))

    def relevance(index: int) -> int:
        words = re.findall(r"\w+", paragraphs[index].casefold())
        return len(terms.intersection(words))

    ranked = sorted(range(len(paragraphs)), key=relevance, reverse=True)
    return [extract_excerpt(paragraphs[i], queries) for i in sorted(ranked[:limit])]
