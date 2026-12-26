from typing import Any

import logging
from asyncio import Semaphore, TaskGroup

from src.courses.ai.agents.theorist import call_theory_agent
from src.courses.ai.prompts.generation.content_blocks import CONTENT_BLOCK_REQUEST
from src.courses.ai.prompts.generation.research import FindInformation, KnowledgeBlock
from src.courses.ai.prompts.models import LessonStructure
from src.courses.ai.schemas.contexts import Context
from src.courses.domain.catalog.enums import ContentType

logger = logging.getLogger(__name__)


def _build_prompt(
    knowledge: KnowledgeBlock,
    research: FindInformation,
    content_type: ContentType,
) -> str:
    facts = []
    citations: dict[str, list[str]] = {}

    for fact_id in knowledge.fact_ids:
        fact = research.facts.get(fact_id)
        if fact is None:
            continue

        facts.append(f"[{fact_id}] {fact.claim}")

        if (
            not knowledge.is_derived(content_type)
            and fact.evidence
            and fact.evidence != fact.claim
        ):
            citations.setdefault(fact.evidence, []).append(fact_id)

    for evidence, ids in citations.items():
        facts.append(f"Цитата для {', '.join(ids)}: {evidence}")

    return CONTENT_BLOCK_REQUEST.format(
        task=knowledge.generation_task,
        shared_context=research.plan.shared_context or "—",
        facts="\n".join(facts),
    )


async def _generate_block(
    *,
    context: Context,
    semaphore: Semaphore,
    content_type: ContentType,
    knowledge: KnowledgeBlock,
    research: FindInformation,
) -> tuple[int, dict[str, Any] | None]:
    prompt = _build_prompt(knowledge, research, content_type)

    async with semaphore:
        block = await call_theory_agent(
            context=context,
            content_type=content_type,
            prompt=prompt,
        )

    allowed_fact_ids = set(knowledge.fact_ids)

    if content_type == ContentType.IMAGE:
        used_fact_ids = knowledge.fact_ids
    else:
        used_fact_ids = [fact_id for fact_id in block.sources if fact_id in allowed_fact_ids]

    result = block.model_dump(mode="json")
    result["sources"] = list(
        dict.fromkeys(
            research.facts[fact_id].source
            for fact_id in used_fact_ids
            if fact_id in research.facts
        )
    )

    return knowledge.block_id, result


async def generate_lesson_content(
    *,
    context: Context,
    structure: LessonStructure,
    research: FindInformation,
    semaphore: Semaphore,
) -> dict[int, dict[str, Any]]:
    knowledge_by_block = {
        knowledge.block_id: knowledge for knowledge in research.plan.knowledge_of_blocks
    }

    tasks = []

    async with TaskGroup() as group:
        for block_id, specification in enumerate(structure.content_plan, start=1):
            knowledge = knowledge_by_block.get(block_id)
            if knowledge is None:
                logger.info("Skipping block %s: no research plan", block_id)
                continue

            if not any(fact_id in research.facts for fact_id in knowledge.fact_ids):
                logger.info("Skipping block %s: no available facts", block_id)
                continue

            tasks.append(
                group.create_task(
                    _generate_block(
                        context=context,
                        semaphore=semaphore,
                        content_type=specification.content_type,
                        knowledge=knowledge,
                        research=research,
                    )
                )
            )

    return {
        block_id: content
        for task in tasks
        for block_id, content in [task.result()]
        if content is not None
    }
