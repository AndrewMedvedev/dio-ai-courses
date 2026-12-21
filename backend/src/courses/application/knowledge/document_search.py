import re
from collections.abc import Iterator

from src.courses.application.knowledge.dtos import DocumentFragment, DocumentMatch, DocumentQuery

MAX_FALLBACK_TERMS = 8

EXCERPT_LENGTH = 370
EXCERPT_PREFIX = 90
PREVIOUS_CHARS = 200
NEXT_CHARS = 240


def prepare_query(text: str) -> DocumentQuery:
    terms = dict.fromkeys(re.findall(r"\w{3,}", text.lower()))
    words = list(terms)[:MAX_FALLBACK_TERMS]
    return DocumentQuery(text=text, fallback_terms=words if len(words) > 1 else [])


def extract_excerpt(text: str, queries: list[str]) -> str:
    value = text.lower()
    exact = [value.find(query.lower()) for query in queries]
    index = min((pos for pos in exact if pos >= 0), default=-1)
    if index < 0:
        stems = set(re.findall(r"\b\w{3,5}", " ".join(queries).lower()))
        positions = [m.start() for m in re.finditer(r"\b\w{3,5}", value) if m[0] in stems]
        index = max(
            positions,
            key=lambda pos: sum(stem in value[pos : pos + 240] for stem in stems),
            default=0,
        )
    start = max(0, min(index - EXCERPT_PREFIX, len(text) - EXCERPT_LENGTH))
    end = start + EXCERPT_LENGTH
    if start:
        boundary = text.rfind(". ", max(0, start - 100), start)
        if boundary >= 0:
            start = boundary + 2
    stop = text.find(". ", end, end + 120)
    return text[start : stop + 1 if stop >= 0 else end]


def select_neighbors(
    hit: DocumentMatch, excerpt: str, queries: list[str]
) -> Iterator[tuple[str, DocumentFragment]]:
    before = hit.previous
    if (
        before
        and hit.fragment.text.startswith(excerpt)
        and (
            before.text.rstrip().endswith(":")
            or excerpt[:1].islower()
            or any(q.casefold() in before.text.casefold() for q in queries)
        )
    ):
        yield "До", before

    after = hit.next
    if (
        after
        and hit.fragment.text.endswith(excerpt)
        and (
            not excerpt.rstrip().endswith((".", "!", "?"))
            or re.match(
                r"(?i)\s*(однако|при этом|кроме|примечание|важно|если|"
                r"исключение|[-•]|\d+[.)])",
                after.text,
            )
        )
    ):
        yield "После", after
