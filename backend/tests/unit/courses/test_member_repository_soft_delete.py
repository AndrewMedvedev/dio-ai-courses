import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from sqlalchemy.dialects import postgresql

from src.courses.infra.enrollment.database.repos import member as member_repository_module
from src.courses.infra.enrollment.database.repos.member import SqlMemberRepository


def test_member_identity_lookup_excludes_soft_deleted_rows() -> None:
    async def run() -> None:
        result = SimpleNamespace(scalar_one_or_none=lambda: None)
        session = SimpleNamespace(execute=AsyncMock(return_value=result))
        repository = object.__new__(SqlMemberRepository)
        repository._session = session

        assert await repository.read_with_course_id(uuid4(), uuid4()) is None

        statement = session.execute.await_args.args[0]
        sql = str(statement.compile(dialect=postgresql.dialect()))
        assert "members.deleted_at IS NULL" in sql

    asyncio.run(run())


def test_member_course_list_excludes_soft_deleted_rows(monkeypatch) -> None:
    async def run() -> None:
        captured = {}

        async def fake_paginate(**kwargs):
            captured.update(kwargs)

        monkeypatch.setattr(member_repository_module, "paginate", fake_paginate)
        repository = object.__new__(SqlMemberRepository)
        repository._session = object()

        await repository.find_by_course(uuid4(), SimpleNamespace())

        sql = str(captured["stmt"].compile(dialect=postgresql.dialect()))
        assert "members.deleted_at IS NULL" in sql

    asyncio.run(run())
