"""Shared helpers for isolated PostgreSQL course integration tests."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection


def install_uuidv7_helper_before_create(target, connection: Connection, **kwargs) -> None:
    """Install and verify a schema-local UUIDv7 function before ORM DDL."""
    schema_map = connection.get_execution_options().get("schema_translate_map", {})
    schema = schema_map.get(None)
    if schema is None:
        return

    quoted_schema = connection.dialect.identifier_preparer.quote_identifier(schema)
    connection.execute(text(f"SET LOCAL search_path TO {quoted_schema}, pg_catalog"))
    connection.execute(
        text(
            f"CREATE OR REPLACE FUNCTION {quoted_schema}.uuid_generate_v7() "
            "RETURNS uuid LANGUAGE sql AS 'SELECT pg_catalog.uuidv7()'"
        )
    )
    connection.execute(
        text(
            f"CREATE TABLE {quoted_schema}._uuidv7_default_probe "
            "(id uuid DEFAULT uuid_generate_v7() NOT NULL)"
        )
    )
    generated = connection.execute(
        text(f"INSERT INTO {quoted_schema}._uuidv7_default_probe DEFAULT VALUES RETURNING id")
    ).scalar_one()
    if UUID(str(generated)).version != 7:
        raise AssertionError("uuid_generate_v7() server DEFAULT did not produce UUIDv7")
    connection.execute(text(f"DROP TABLE {quoted_schema}._uuidv7_default_probe"))
