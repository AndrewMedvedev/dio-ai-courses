from typing import Self

import re
from collections import Counter

from pydantic import BaseModel, Field

from src.courses.ai.prompts.generation.research import (
    FactCandidate,
    FactId,
    ResearchFact,
    ResearchResult,
    ResearchToolResult,
)
from src.courses.application.knowledge.document_search import EXCERPT_LENGTH


class Evidence(BaseModel):
    text: str
    title: str
    ref: str | None = None
    url: str | None = None

    def to_fact(self, candidate: FactCandidate) -> ResearchFact:
        return ResearchFact(
            question_ids=sorted(set(candidate.question_ids)),
            claim=candidate.claim,
            evidence=self.text,
            source_title=self.title,
            source_ref=self.ref,
            source_url=self.url,
            source_organization=candidate.source_organization,
            date_publication=candidate.date_publication,
        )


class ResearchSession(BaseModel):
    """Общие результаты урока и локальные источники одного исследователя."""

    questions: list[str] = Field(default_factory=list, max_length=10)
    assigned: dict[int, str] = Field(default_factory=dict)
    facts: dict[FactId, ResearchFact] = Field(default_factory=dict)
    covered: set[int] = Field(default_factory=set)
    documents_searched: bool = False

    navigation: dict[str, str] = Field(default_factory=dict)
    seen: set[str] = Field(default_factory=set)
    evidence: dict[int, Evidence] = Field(default_factory=dict)
    titles: dict[str, str] = Field(default_factory=dict)

    @property
    def missing(self) -> list[int]:
        return [i for i in range(1, len(self.questions) + 1) if i not in self.covered]

    def select_questions(self, question_ids: list[int]) -> None:
        self.assigned = {
            i: self.questions[i - 1] for i in self.missing if not question_ids or i in question_ids
        }

    def for_external_search(self, question_ids: list[int]) -> Self:
        # Веб-агент может ссылаться только на фрагменты, которые получил сам.
        external = type(self)(questions=self.questions)
        external.facts = self.facts
        external.covered = self.covered
        external.select_questions(question_ids)
        return external

    def research_task(self, task: str) -> str:
        if not self.assigned:
            return task
        lines = [task, "Вопросы (сохрани исходные номера):"]
        lines.extend(f"{i}. {text}" for i, text in self.assigned.items())
        known = [
            fact.claim
            for fact in self.facts.values()
            if not self.assigned.keys().isdisjoint(fact.question_ids)
        ]
        if known:
            lines.append("Уже проверено, не повторяй:\n" + "\n".join(known))
        return "\n".join(lines)

    def mark_document(self, ref: str, title: str, text: str) -> str:
        # Разделяем длинные блоки по границам предложений, не переписывая оригинал.
        lines = []
        start = 0
        for boundary in re.finditer(r"(?<=[.!?])\s+|\n+", text):
            if boundary.start() - start >= EXCERPT_LENGTH:
                part = text[start : boundary.start()]
                lines.append(self.mark(Evidence(text=part, title=title, ref=ref)))
                start = boundary.end()
        if text[start:].strip():
            lines.append(self.mark(Evidence(text=text[start:], title=title, ref=ref)))
        return "\n".join(lines)

    def mark(self, source: Evidence) -> str:
        index = len(self.evidence) + 1
        self.evidence[index] = source
        return f"[E{index}] {source.text}"

    def accept_result(self, research: ResearchResult) -> ResearchToolResult:
        accepted = {}
        errors: Counter[str] = Counter()
        complete = set(research.covered_question_ids)
        answered = set()
        for candidate in research.facts:
            source = self.evidence.get(candidate.evidence_id)
            questions = set(candidate.question_ids)
            if not source or not source.text.strip():
                errors["unknown_evidence"] += 1
                complete -= questions
                continue
            if self.questions and (not questions or not questions.issubset(self.assigned)):
                errors["invalid_question"] += 1
                complete -= questions
                continue
            key = self.register(source.to_fact(candidate))
            accepted[key] = self.facts[key]
            answered.update(questions)
        self.covered.update(complete & answered)
        partial = bool(accepted) and bool(self.assigned.keys() - self.covered)
        return ResearchToolResult(
            status="incomplete" if errors or partial else research.status,
            facts=accepted,
            rejected_count=errors.total(),
            rejection_reasons=dict(errors),
            missing_question_ids=self.missing,
            missing_information=research.missing_information,
            limitations=research.limitations,
            candidate_urls=research.candidate_urls,
        )

    def register(self, fact: ResearchFact) -> str:
        for key, existing in self.facts.items():
            if existing.identity == fact.identity:
                existing.question_ids = sorted(set(existing.question_ids + fact.question_ids))
                return key
        key = f"F{len(self.facts) + 1}"
        self.facts[key] = fact
        return key
