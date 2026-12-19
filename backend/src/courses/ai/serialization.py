from typing import Protocol

from collections.abc import Awaitable, Callable
from functools import lru_cache, wraps

from pydantic import TypeAdapter


class TypedNode[T, R](Protocol):
    def __call__(self, state: T) -> Awaitable[R]: ...


@lru_cache
def get_state_adapter(state_schema: type) -> TypeAdapter:
    return TypeAdapter(state_schema)


def restore_state[T](state: object, schema: type[T]) -> T:
    return get_state_adapter(schema).validate_python(state)


def typed_node[T, R](
    schema: type[T],
    node: Callable[[T], Awaitable[R]],
) -> TypedNode[T, R]:
    @wraps(node)
    async def wrapper(state: T) -> R:
        return await node(restore_state(state, schema))

    return wrapper
