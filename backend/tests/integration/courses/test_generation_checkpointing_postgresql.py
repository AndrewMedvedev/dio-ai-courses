"""PostgreSQL checkpointer integration tests isolated to a disposable schema."""

from __future__ import annotations

from typing import TypedDict

import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from ddf.infra.database.sqlalchemy.base import Base
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, StateGraph
from postgresql_helpers import install_uuidv7_helper_before_create
from psycopg import AsyncConnection
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from sqlalchemy import event, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.core.database.config import postgres_config
from src.courses.ai.helper import invoke_or_resume
from src.courses.domain.generation.enums import GenerationStatus
from src.courses.infra.catalog import tasks as generation_tasks
from src.courses.infra.generation.database.models import GenerationSessionOrm
from src.courses.infra.generation.database.repos.generation_session import (
    SqlGenerationSessionRepository,
)


class GenerationState(TypedDict, total=False):
    first_step: str
    final_result: str


def _build_graph(checkpointer: AsyncPostgresSaver, calls: dict[str, int]):
    async def first_step(state: GenerationState) -> GenerationState:
        calls["first"] += 1
        return {"first_step": "checkpointed value"}

    async def second_step(state: GenerationState) -> GenerationState:
        calls["second"] += 1
        if calls["second"] == 1:
            raise RuntimeError("simulated worker interruption")
        return {"final_result": state["first_step"] + "; finished"}

    builder = StateGraph(GenerationState)
    builder.add_node("first_step", first_step)
    builder.add_node("second_step", second_step)
    builder.add_edge(START, "first_step")
    builder.add_edge("first_step", "second_step")
    builder.add_edge("second_step", END)
    return builder.compile(checkpointer=checkpointer)


async def _run_postgres_checkpoint_recovery() -> None:
    url = make_url(postgres_config.psycopg_uri)
    if (
        url.host != "localhost"
        or url.port != 5433
        or url.database != "database"
        or url.username != "user"
    ):
        raise AssertionError("Refusing PostgreSQL URL outside the configured local test target")

    schema = f"generation_checkpoint_{uuid4().hex}"
    async with await AsyncConnection.connect(
        postgres_config.psycopg_uri, autocommit=True, row_factory=dict_row
    ) as admin:
        await admin.execute(f'CREATE SCHEMA "{schema}"')

    conninfo = make_conninfo(
        postgres_config.psycopg_uri,
        options=f"-c search_path={schema}",
    )
    calls = {"first": 0, "second": 0}
    thread_id = str(uuid4())
    config = {"configurable": {"thread_id": thread_id}}
    repo = AsyncMock()
    repo.transition.return_value = True
    session = AsyncMock()
    context = MagicMock()
    context.message.task_id = thread_id
    context.message.labels = {"retries_left": "1"}
    pool = AsyncConnectionPool(
        conninfo=conninfo,
        min_size=1,
        max_size=2,
        open=False,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )

    try:
        await pool.open()
        checkpointer = AsyncPostgresSaver(conn=pool)
        await checkpointer.setup()
        graph = _build_graph(checkpointer, calls)
        invoke = AsyncMock(wraps=invoke_or_resume)
        original_invoke = generation_tasks.invoke_or_resume
        generation_tasks.invoke_or_resume = invoke
        args = {"graph": graph, "input_data": {}, "config": config}

        try:
            with pytest.raises(RuntimeError, match="simulated worker interruption"):
                await generation_tasks.generation_lifecycle(args, repo, session, context)
        finally:
            generation_tasks.invoke_or_resume = original_invoke

        checkpoint = await graph.aget_state(config)
        assert checkpoint.values["first_step"] == "checkpointed value"
        assert checkpoint.next == ("second_step",)
        assert calls == {"first": 1, "second": 1}
        await pool.close()

        # Reopen a fresh pool and saver to verify the checkpoint is persisted in PostgreSQL,
        # rather than retained in the previous connection or graph instance.
        pool = AsyncConnectionPool(
            conninfo=conninfo,
            min_size=1,
            max_size=2,
            open=False,
            kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
        )
        await pool.open()
        checkpointer = AsyncPostgresSaver(conn=pool)
        graph = _build_graph(checkpointer, calls)
        persisted = await graph.aget_state(config)
        assert persisted.values["first_step"] == "checkpointed value"
        assert persisted.next == ("second_step",)

        repo.transition.reset_mock()
        repo.transition.return_value = True
        generation_tasks.invoke_or_resume = invoke_or_resume
        await generation_tasks.generation_lifecycle(
            {"graph": graph, "input_data": {}, "config": config}, repo, session, context
        )

        assert calls == {"first": 1, "second": 2}
        final_snapshot = await graph.aget_state(config)
        assert final_snapshot.next == ()
        assert final_snapshot.values["final_result"] == "checkpointed value; finished"
        repo.transition.assert_any_await(
            thread_id,
            from_statuses={GenerationStatus.RUNNING},
            to_status=GenerationStatus.COMPLETED,
        )
    finally:
        await pool.close()
        async with await AsyncConnection.connect(
            postgres_config.psycopg_uri, autocommit=True, row_factory=dict_row
        ) as admin:
            await admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')


def test_postgres_checkpointer_recovers_after_pool_restart() -> None:
    asyncio.run(asyncio.wait_for(_run_postgres_checkpoint_recovery(), timeout=60))


async def _run_postgres_generation_status_transitions() -> None:
    url = make_url(postgres_config.uri)
    if (
        url.host != "localhost"
        or url.port != 5433
        or url.database != "database"
        or url.username != "user"
    ):
        raise AssertionError("Refusing PostgreSQL URL outside the configured local test target")

    schema = f"generation_status_{uuid4().hex}"
    engine = create_async_engine(postgres_config.uri)
    isolated_engine = engine.execution_options(schema_translate_map={None: schema})
    schema_created = False
    original_invoke = generation_tasks.invoke_or_resume

    try:
        async with engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        schema_created = True
        event.listen(Base.metadata, "before_create", install_uuidv7_helper_before_create)
        try:
            async with isolated_engine.begin() as connection:
                await connection.run_sync(
                    lambda sync: Base.metadata.create_all(
                        sync, tables=[GenerationSessionOrm.__table__]
                    )
                )
        finally:
            event.remove(Base.metadata, "before_create", install_uuidv7_helper_before_create)

        factory = async_sessionmaker(isolated_engine, expire_on_commit=False)
        async with factory() as db_session:
            now = datetime.now(UTC)
            cases = [
                (
                    f"cancelled-{uuid4()}",
                    asyncio.CancelledError(),
                    "0",
                    GenerationStatus.CANCELLED,
                ),
                (
                    f"exhausted-{uuid4()}",
                    RuntimeError("last attempt failed"),
                    "0",
                    GenerationStatus.FAILED,
                ),
                (
                    f"retrying-{uuid4()}",
                    RuntimeError("retryable failure"),
                    "2",
                    GenerationStatus.RUNNING,
                ),
            ]
            for key, failure, retries_left, expected_status in cases:
                db_session.add(
                    GenerationSessionOrm(
                        id=uuid4(),
                        created_at=now,
                        updated_at=now,
                        deleted_at=None,
                        creator_id=uuid4(),
                        status=GenerationStatus.PENDING.value,
                        generation_key=key,
                    )
                )
            await db_session.commit()

            for session_key, failure, retries_left, expected_status in cases:
                repository = object.__new__(SqlGenerationSessionRepository)
                repository._session = db_session
                invoke = AsyncMock(side_effect=failure)
                generation_tasks.invoke_or_resume = invoke
                context = MagicMock()
                context.message.task_id = session_key
                context.message.labels = {"retries_left": retries_left}

                if isinstance(failure, asyncio.CancelledError):
                    with pytest.raises(asyncio.CancelledError):
                        await generation_tasks.generation_lifecycle(
                            {}, repository, db_session, context
                        )
                else:
                    with pytest.raises(RuntimeError):
                        await generation_tasks.generation_lifecycle(
                            {}, repository, db_session, context
                        )

                stored = await repository.read_with_generation_key(session_key)
                assert stored is not None
                assert stored.status is expected_status
                assert invoke.await_count == 1
    finally:
        generation_tasks.invoke_or_resume = original_invoke
        if schema_created:
            async with engine.begin() as connection:
                await connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        await engine.dispose()


def test_postgres_generation_status_transitions() -> None:
    asyncio.run(asyncio.wait_for(_run_postgres_generation_status_transitions(), timeout=60))
