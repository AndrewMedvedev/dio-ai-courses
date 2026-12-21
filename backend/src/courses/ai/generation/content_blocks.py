from typing import Any

import logging
import re
from asyncio import Semaphore, gather

from langgraph.func import task
from pydantic import ValidationError

from src.courses.ai.agents.theorist import call_theory_agent, review_block
from src.courses.ai.prompts.generation.content_blocks import (
    CONTENT_BLOCK_REQUEST,
    LESSON_DRAFT_REQUEST,
)
from src.courses.ai.prompts.generation.research import FindInformation, KnowledgeBlock
from src.courses.ai.prompts.models import LessonStructure
from src.courses.ai.schemas.contexts import Context
from src.courses.application.catalog.dtos import AnyContentBlock, QuizBlock
from src.courses.domain.catalog.enums import ContentType

logger = logging.getLogger(__name__)
MAX_BLOCK_ATTEMPTS = 2
CODE = re.compile(r"```.*?```|`[^`]*`", re.DOTALL)
PLACEHOLDER = re.compile(r"\b[А-ЯЁ]{3,}_(?:[А-ЯЁ]+|\d+)\b|\[F\d+\]")
MIXED_ALPHABETS = re.compile(r"[а-яё]{2,}[a-z]{2,}|[a-z]{2,}[а-яё]{2,}")


def _content_issue(block: AnyContentBlock) -> str | None:
    if isinstance(block, QuizBlock):
        text = " ".join(f"{q.question} {q.answer}" for q in block.questions)
    else:
        text = getattr(block, "explanation", "") or getattr(block, "md_content", "")
    text = CODE.sub("", text)
    if PLACEHOLDER.search(text):
        return "Удали служебные ID и незаполненные шаблоны."
    mixed = MIXED_ALPHABETS.search(text)
    if mixed:
        return f"Проверь смешение алфавитов в слове: {mixed[0]}"
    return None


def _build_prompt(
    knowledge: KnowledgeBlock, research: FindInformation, *, include_quotes: bool
) -> str:
    lines = []
    quoted = set()
    for key in knowledge.fact_ids:
        fact = research.facts[key]
        lines.append(f"[{key}] {fact.claim}")
        if include_quotes and fact.evidence != fact.claim and fact.evidence not in quoted:
            lines.append(f"Цитата: {fact.evidence}")
            quoted.add(fact.evidence)
    return CONTENT_BLOCK_REQUEST.format(
        task=knowledge.generation_task,
        shared_context=research.plan.shared_context or "—",
        facts="\n".join(lines),
    )


async def _validate_block(
    block: AnyContentBlock,
    knowledge: KnowledgeBlock,
    research: FindInformation,
) -> str | None:
    if not block.sources or not set(block.sources).issubset(knowledge.fact_ids):
        return "В sources нужны только ID использованных фактов из задания."
    if issue := _content_issue(block):
        return issue

    used = {key: research.facts[key] for key in block.sources}
    covered = {q for fact in used.values() for q in fact.question_ids}
    missing = set(knowledge.question_ids) - covered
    if missing:
        keys = [
            key
            for key in knowledge.fact_ids
            if missing.intersection(research.facts[key].question_ids)
        ]
        return f"Раскрой пропущенные сведения по фактам {keys} и укажи источники."

    if knowledge.block_id == research.plan.review_block_id:
        quotes = [f"[{key}] {fact.evidence}" for key, fact in used.items()]
        evidence = "\n".join([knowledge.generation_task, research.plan.shared_context, *quotes])
        return await review_block(block, evidence)
    return None


@task
async def generate_content_block(
    context: Context,
    semaphore: Semaphore,
    research: FindInformation,
    content_type: ContentType,
    knowledge: KnowledgeBlock,
    *,
    draft: bool = False,
) -> tuple[int, dict[str, Any] | None]:
    index = knowledge.block_id
    prompt = _build_prompt(
        knowledge, research, include_quotes=not knowledge.is_derived(content_type)
    )
    attempts = 1 if draft or content_type == ContentType.IMAGE else MAX_BLOCK_ATTEMPTS
    async with semaphore:
        for attempt in range(1, attempts + 1):
            try:
                block = await call_theory_agent(
                    context=context, content_type=content_type, prompt=prompt
                )
                if draft:
                    block.sources = [key for key in block.sources if key in knowledge.fact_ids]
                elif content_type == ContentType.IMAGE:
                    block.sources = knowledge.fact_ids
                elif issue := await _validate_block(block, knowledge, research):
                    logger.warning("Block %s attempt %s: %s", index, attempt, issue)
                    prompt += f"\nИсправь ошибку прошлой попытки: {issue}"
                    continue
                return index, block.model_dump(mode="json")
            except ValidationError:
                logger.warning("Invalid response for block %s", index, exc_info=True)
            except ValueError as exc:
                logger.warning("Block %s: %s", index, exc)
                break
    return index, None


async def generate_lesson_content(
    *,
    context: Context,
    structure: LessonStructure,
    research: FindInformation,
    audience: str,
    semaphore: Semaphore,
) -> dict[int, dict[str, Any]]:
    theory = []
    reinforcement = []
    for block in research.plan.knowledge_of_blocks:
        content_type = structure.content_plan[block.block_id - 1].content_type
        if block.is_derived(content_type):
            reinforcement.append((content_type, block))
        else:
            theory.append((content_type, block))

    draft = all(kind == ContentType.IMAGE for kind, _ in theory)
    if draft:
        prompt = LESSON_DRAFT_REQUEST.format(
            title=structure.title,
            audience=audience,
            objectives="; ".join(structure.learning_objectives),
            questions="; ".join(structure.research_questions),
        )
        summary = KnowledgeBlock(block_id=1, generation_task=prompt, fact_ids=list(research.facts))
        theory = [(ContentType.TEXT, summary)]
        reinforcement.clear()

    tasks = [
        generate_content_block(context, semaphore, research, kind, block, draft=draft)
        for kind, block in theory
    ]
    results = await gather(*tasks)
    explained = set()
    for _, result in results:
        if result and result["content_type"] != ContentType.IMAGE:
            explained.update(result["sources"])

    exercises = []
    for kind, block in reinforcement:
        facts = [key for key in block.fact_ids if key in explained]
        if facts:
            exercise = block.model_copy(update={"fact_ids": facts})
            exercises.append(generate_content_block(context, semaphore, research, kind, exercise))
    results.extend(await gather(*exercises))

    blocks = {}
    for index, result in results:
        if result is not None:
            sources = [research.facts[key].source for key in result["sources"]]
            blocks[index] = {**result, "sources": list(dict.fromkeys(sources))}
    return blocks
