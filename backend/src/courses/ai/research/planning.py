from src.courses.ai.prompts.generation.research import (
    RESEARCH_CORRECTION,
    FindInformation,
    KnowledgeBlock,
    ResearchPlan,
)
from src.courses.ai.prompts.models import LessonStructure
from src.courses.ai.research.session import ResearchSession
from src.courses.domain.catalog.enums import ContentType


def build_research(
    lesson: LessonStructure,
    session: ResearchSession,
    plan: ResearchPlan,
    correction: ResearchPlan | None = None,
) -> FindInformation:
    blocks: dict[int, KnowledgeBlock] = {}
    questions = set(range(1, len(lesson.research_questions) + 1))
    pending = questions.copy()
    candidates = list(plan.knowledge_of_blocks)
    unresolved = set(plan.unresolved_questions)
    shared_context = plan.shared_context
    review = plan.review_block_id
    if correction:
        candidates.extend(correction.knowledge_of_blocks)
        unresolved.update(correction.unresolved_questions)
        shared_context = shared_context or correction.shared_context
        review = review or correction.review_block_id

    for block in candidates:
        index = block.block_id
        if index in blocks or index > len(lesson.content_plan):
            continue
        keys = [key for key in dict.fromkeys(block.fact_ids) if key in session.facts]
        if keys:
            blocks[index] = block.model_copy(update={"fact_ids": keys})

    for index in sorted(blocks):
        block = blocks[index]
        kind = lesson.content_plan[index - 1].content_type
        if kind == ContentType.IMAGE or block.is_derived(kind):
            block.question_ids = []
            continue
        supported = {q for key in block.fact_ids for q in session.facts[key].question_ids}
        block.question_ids = sorted(pending.intersection(block.question_ids, supported))
        pending.difference_update(block.question_ids)

    if review and (
        review not in blocks or lesson.content_plan[review - 1].content_type == ContentType.IMAGE
    ):
        review = None
    missing = pending.union(session.missing, unresolved & questions)
    checked = ResearchPlan(
        shared_context=shared_context,
        knowledge_of_blocks=[blocks[i] for i in sorted(blocks)],
        unresolved_questions=sorted(missing),
        review_block_id=review,
    )
    status = "complete"
    if not session.facts:
        status = "not_found"
    elif missing or len(blocks) != len(lesson.content_plan) or not session.documents_searched:
        status = "incomplete"
    return FindInformation(status=status, plan=checked, facts=session.facts)


def correction_prompt(lesson: LessonStructure, research: FindInformation) -> str | None:
    present = {block.block_id for block in research.plan.knowledge_of_blocks}
    if not research.facts or len(present) == len(lesson.content_plan):
        return None

    lines = [RESEARCH_CORRECTION, f"Общий контекст: {research.plan.shared_context}"]
    for index, spec in enumerate(lesson.content_plan, 1):
        if index not in present:
            lines.append(f"Блок {index} ({spec.content_type.value}): {spec.prompt}")
    lines.extend(
        f"Вопрос {q}: {lesson.research_questions[q - 1]}"
        for q in research.plan.unresolved_questions
    )
    lines.extend(
        f"{key} {fact.question_ids}: {fact.claim}" for key, fact in research.facts.items()
    )
    return "\n".join(lines)
