from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph

from src.courses.ai.schemas.contexts import RuntimeContext
from src.courses.ai.serialization import restore_state


async def invoke_or_resume(
    graph: CompiledStateGraph[Any, Any, Any, Any],
    *,
    input_data: dict[str, Any],
    config: RunnableConfig,
    context: RuntimeContext | None = None,
) -> dict[str, Any]:
    state_schema = graph.builder.state_schema
    snapshot = await graph.aget_state(config)

    if not snapshot.next and snapshot.values:
        return restore_state(dict(snapshot.values), state_schema)

    result = await graph.ainvoke(
        None if snapshot.next else input_data,
        config=config,
        context=context,
        durability="sync",
    )

    return restore_state(result, state_schema)
