from src.courses.ai.prompts.generation.research import (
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

    if correction:
        candidates.extend(correction.knowledge_of_blocks)
        unresolved.update(correction.unresolved_questions)
        shared_context = shared_context or correction.shared_context

    for block in candidates:
        index = block.block_id
        if index in blocks or index > len(lesson.content_plan):
            continue
        keys = [key for key in dict.fromkeys(block.fact_ids) if key in session.facts]
        if keys:
            blocks[index] = block.model_copy(update={"fact_ids": keys})

    explained_facts: set[str] = set()
    for index in sorted(blocks):
        block = blocks[index]
        kind = lesson.content_plan[index - 1].content_type
        if kind == ContentType.IMAGE:
            block.question_ids = []
            continue
        if block.is_derived(kind):
            block.question_ids = []
            block.fact_ids = [key for key in block.fact_ids if key in explained_facts]
            continue

        explained_facts.update(block.fact_ids)
        supported = {q for key in block.fact_ids for q in session.facts[key].question_ids}
        block.question_ids = sorted(pending.intersection(block.question_ids, supported))
        pending.difference_update(block.question_ids)

    missing = pending.union(session.missing, unresolved & questions)
    checked = ResearchPlan(
        shared_context=shared_context,
        knowledge_of_blocks=[blocks[i] for i in sorted(blocks) if blocks[i].fact_ids],
        unresolved_questions=sorted(missing),
    )
    status = "complete"
    if not session.facts:
        status = "not_found"
    elif (
        missing
        or len(checked.knowledge_of_blocks) != len(lesson.content_plan)
        or not session.documents_searched
    ):
        status = "incomplete"
    return FindInformation(status=status, plan=checked, facts=session.facts)
