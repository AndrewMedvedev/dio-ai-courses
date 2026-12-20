from __future__ import annotations

from typing import TypedDict

import asyncio
import os
from unittest.mock import AsyncMock, MagicMock, call
from uuid import uuid4

os.environ.setdefault("SRV_COURSE_BASE_URL", "http://localhost")
os.environ.setdefault("SRV_COURSE_CLIENT_ID", "test")
os.environ.setdefault("SRV_COURSE_CLIENT_SECRET", "test")

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from src.courses.ai.helper import invoke_or_resume
from src.courses.domain.generation.enums import GenerationStatus
from src.courses.infra.catalog import tasks as generation_tasks

generation_lifecycle = generation_tasks.generation_lifecycle


class GenerationState(TypedDict, total=False):
    first_step: str
    final_result: str


def _build_graph(*, fail_once: bool = False):
    calls = {"first": 0, "second": 0}

    async def first_step(state: GenerationState) -> GenerationState:
        calls["first"] += 1
        return {"first_step": "checkpointed value"}

    async def second_step(state: GenerationState) -> GenerationState:
        calls["second"] += 1
        if fail_once and calls["second"] == 1:
            raise RuntimeError("simulated interruption")
        return {"final_result": state["first_step"] + "; finished"}

    builder = StateGraph(GenerationState)
    builder.add_node("first_step", first_step)
    builder.add_node("second_step", second_step)
    builder.add_edge(START, "first_step")
    builder.add_edge("first_step", "second_step")
    builder.add_edge("second_step", END)
    graph = builder.compile(checkpointer=InMemorySaver())
    return graph, calls


def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


@pytest.mark.asyncio
async def test_invoke_or_resume_restores_checkpoint_after_interruption():
    graph, calls = _build_graph(fail_once=True)
    config = _config(str(uuid4()))
    args = {"graph": graph, "input_data": {}, "config": config}

    with pytest.raises(RuntimeError, match="simulated interruption"):
        await invoke_or_resume(**args)

    snapshot = await graph.aget_state(config)
    assert snapshot.values["first_step"] == "checkpointed value"
    assert snapshot.next == ("second_step",)

    result = await invoke_or_resume(**args)

    assert result["final_result"] == "checkpointed value; finished"
    assert calls == {"first": 1, "second": 2}


@pytest.mark.asyncio
async def test_invoke_or_resume_returns_final_checkpoint_without_running_nodes():
    graph, calls = _build_graph()
    config = _config(str(uuid4()))
    args = {"graph": graph, "input_data": {}, "config": config}
    expected = await invoke_or_resume(**args)
    calls["first"] = 0
    calls["second"] = 0

    result = await invoke_or_resume(**args)

    assert result == expected
    assert result["final_result"] == "checkpointed value; finished"
    assert calls == {"first": 0, "second": 0}


@pytest.mark.asyncio
async def test_generation_lifecycle_marks_session_completed_after_final_checkpoint():
    task_id = str(uuid4())
    graph, calls = _build_graph()
    args = {"graph": graph, "input_data": {}, "config": _config(task_id)}
    repo = AsyncMock()
    repo.transition.return_value = True
    session = AsyncMock()
    taskiq_context = MagicMock()
    taskiq_context.message.task_id = task_id
    taskiq_context.message.labels = {"retries_left": "0"}

    await generation_lifecycle(args, repo, session, taskiq_context)
    assert calls == {"first": 1, "second": 1}

    calls["first"] = 0
    calls["second"] = 0

    await generation_lifecycle(args, repo, session, taskiq_context)

    assert calls == {"first": 0, "second": 0}
    assert repo.transition.await_count == 4
    repo.transition.assert_any_await(
        task_id,
        from_statuses={GenerationStatus.RUNNING},
        to_status=GenerationStatus.COMPLETED,
    )
    assert session.commit.await_count == 4


def _lifecycle_context(task_id: str, *, retries_left: int = 0):
    context = MagicMock()
    context.message.task_id = task_id
    context.message.labels = {"retries_left": str(retries_left)}
    return context


@pytest.mark.asyncio
async def test_generation_lifecycle_marks_failed_after_final_attempt(monkeypatch):
    task_id = str(uuid4())
    repo = AsyncMock()
    repo.transition.side_effect = [True, True]
    session = AsyncMock()
    failure = RuntimeError("generation error")
    invoke = AsyncMock(side_effect=failure)
    monkeypatch.setattr(generation_tasks, "invoke_or_resume", invoke)

    with pytest.raises(RuntimeError, match="generation error"):
        await generation_lifecycle({}, repo, session, _lifecycle_context(task_id))

    assert repo.transition.await_args_list == [
        call(
            task_id,
            from_statuses={GenerationStatus.PENDING, GenerationStatus.RUNNING},
            to_status=GenerationStatus.RUNNING,
        ),
        call(
            task_id,
            from_statuses={GenerationStatus.RUNNING},
            to_status=GenerationStatus.FAILED,
        ),
    ]
    invoke.assert_awaited_once_with()
    session.rollback.assert_awaited_once()
    assert session.commit.await_count == 2


@pytest.mark.asyncio
async def test_generation_lifecycle_keeps_running_when_retry_remains(monkeypatch):
    task_id = str(uuid4())
    repo = AsyncMock()
    repo.transition.return_value = True
    session = AsyncMock()
    invoke = AsyncMock(side_effect=RuntimeError("retryable error"))
    monkeypatch.setattr(generation_tasks, "invoke_or_resume", invoke)

    with pytest.raises(RuntimeError, match="retryable error"):
        await generation_lifecycle({}, repo, session, _lifecycle_context(task_id, retries_left=2))

    assert repo.transition.await_count == 1
    assert repo.transition.await_args.kwargs["to_status"] is GenerationStatus.RUNNING
    session.rollback.assert_awaited_once()
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_generation_lifecycle_marks_cancelled_on_task_cancellation(monkeypatch):
    task_id = str(uuid4())
    repo = AsyncMock()
    repo.transition.return_value = True
    session = AsyncMock()
    invoke = AsyncMock(side_effect=asyncio.CancelledError)
    monkeypatch.setattr(generation_tasks, "invoke_or_resume", invoke)

    with pytest.raises(asyncio.CancelledError):
        await generation_lifecycle({}, repo, session, _lifecycle_context(task_id))

    assert repo.transition.await_args_list[-1] == call(
        task_id,
        from_statuses={GenerationStatus.RUNNING, GenerationStatus.CANCELLING},
        to_status=GenerationStatus.CANCELLED,
    )
    session.rollback.assert_awaited_once()
    assert session.commit.await_count == 2


@pytest.mark.asyncio
async def test_generation_lifecycle_cancellation_wins_completion_race(monkeypatch):
    task_id = str(uuid4())
    repo = AsyncMock()
    repo.transition.side_effect = [True, False, True]
    session = AsyncMock()
    invoke = AsyncMock(return_value={})
    monkeypatch.setattr(generation_tasks, "invoke_or_resume", invoke)

    await generation_lifecycle({}, repo, session, _lifecycle_context(task_id))

    assert repo.transition.await_args_list[1:] == [
        call(
            task_id,
            from_statuses={GenerationStatus.RUNNING},
            to_status=GenerationStatus.COMPLETED,
        ),
        call(
            task_id,
            from_statuses={GenerationStatus.CANCELLING},
            to_status=GenerationStatus.CANCELLED,
        ),
    ]
    assert session.commit.await_count == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status", [GenerationStatus.COMPLETED, GenerationStatus.FAILED, GenerationStatus.CANCELLED]
)
async def test_generation_lifecycle_does_not_restart_terminal_session(monkeypatch, status):
    task_id = str(uuid4())
    repo = AsyncMock()
    repo.transition.return_value = False
    repo.read_with_generation_key.return_value = MagicMock(status=status)
    session = AsyncMock()
    invoke = AsyncMock()
    monkeypatch.setattr(generation_tasks, "invoke_or_resume", invoke)

    await generation_lifecycle({}, repo, session, _lifecycle_context(task_id))

    invoke.assert_not_awaited()
    repo.read_with_generation_key.assert_awaited_once_with(task_id)
    session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_generation_lifecycle_finishes_pending_cancellation_without_graph(monkeypatch):
    task_id = str(uuid4())
    repo = AsyncMock()
    repo.transition.side_effect = [False, True]
    repo.read_with_generation_key.return_value = MagicMock(status=GenerationStatus.CANCELLING)
    session = AsyncMock()
    invoke = AsyncMock()
    monkeypatch.setattr(generation_tasks, "invoke_or_resume", invoke)

    await generation_lifecycle({}, repo, session, _lifecycle_context(task_id))

    invoke.assert_not_awaited()
    repo.transition.assert_awaited_with(
        task_id,
        from_statuses={GenerationStatus.CANCELLING},
        to_status=GenerationStatus.CANCELLED,
    )
    session.commit.assert_awaited_once()
