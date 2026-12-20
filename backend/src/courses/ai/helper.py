from typing import Any

import logging

from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph

from src.courses.ai.schemas.contexts import RuntimeContext
from src.courses.ai.serialization import restore_state

logger = logging.getLogger(__name__)


async def invoke_or_resume(
    graph: CompiledStateGraph[Any, Any, Any, Any],
    *,
    input_data: dict[str, Any],
    config: RunnableConfig,
    required_keys: tuple[str, ...] = (),
    context: RuntimeContext | None = None,
) -> dict[str, Any]:
    state_schema = graph.builder.state_schema
    snapshot = await graph.aget_state(config)
    thread_id = config.get("configurable", {}).get("thread_id")

    has_checkpoint = snapshot.metadata is not None
    is_completed = has_checkpoint and not snapshot.next and not snapshot.tasks

    if is_completed:
        logger.info("Graph already completed: thread_id=%s", thread_id)
        result = dict(snapshot.values)
    else:
        logger.info(
            "Graph %s: thread_id=%s step=%s next=%s tasks=%s",
            "resume" if has_checkpoint else "start",
            thread_id,
            snapshot.metadata.get("step") if snapshot.metadata else None,
            snapshot.next,
            [task.name for task in snapshot.tasks],
        )

        result = await graph.ainvoke(
            None if has_checkpoint else input_data,
            config=config,
            context=context,
            durability="sync",
        )

    state = restore_state(result, state_schema)

    missing = [key for key in required_keys if state.get(key) is None]

    if missing:
        raise RuntimeError(
            f"Incomplete graph result: thread_id={thread_id}, "
            f"missing={missing}, keys={list(state)}"
        )

    return state
