from __future__ import annotations

from typing import Any, Literal, Protocol

from asyncio import Semaphore
from collections.abc import Awaitable, Callable, Sequence

from pydantic import BaseModel

from src.shared.infra.services import SrvBaseClient

from .dataclasses import StructuredTool
from .middleware import BaseAgentMiddleware
from .output import OutputStrategy
from .schemas import (
    LLMImageResponse,
    LLMTextResponse,
    StateRuntime,
    ToolCallParsed,
)


class LLMServiceProtocol[RequestT: BaseModel, ResponseT: BaseModel](Protocol):
    response_model: type[ResponseT]
    _client: SrvBaseClient
    runtime: StateRuntime | None
    middlewares: Sequence[BaseAgentMiddleware]
    model: str | None

    async def _send_request(self, request: RequestT, path: str) -> ResponseT:
        """Описывает отправку HTTP-запроса к LLM-провайдеру."""
        ...

    async def _run_loop(self, *args: Any, **kwargs: Any) -> ResponseT:
        """Описывает основной цикл обращения к модели и обработки ответа."""
        ...

    async def _process_response(self, response: ResponseT, *args: Any, **kwargs: Any) -> ResponseT:
        """Описывает финальную обработку ответа перед возвратом результата."""
        ...


class LLMTextServiceProtocol(LLMServiceProtocol, Protocol):
    system_prompt: str | None
    tools: dict[str, StructuredTool] | None
    output_strategy: OutputStrategy | None
    reasoning: Literal["low", "medium", "high"] | None
    temperature: float | None
    semaphore: Semaphore

    async def invoke(self, messages: list[dict[str, Any]]) -> LLMTextResponse: ...

    async def _run_loop(self, messages: list[dict[str, Any]]) -> LLMTextResponse: ...

    def _build_tool_call_handler(self) -> Callable[[ToolCallParsed], Awaitable[dict]]: ...

    def _wrap_with(
        self,
        middleware: BaseAgentMiddleware,
        next_handler: Callable[[ToolCallParsed], Awaitable[dict]],
    ) -> Callable[[ToolCallParsed], Awaitable[dict]]: ...

    async def _process_tool(self, tool: ToolCallParsed) -> dict:
        """Описывает выполнение tool-call и преобразование результата для LLM."""
        ...

    async def _process_response(
        self,
        response: LLMTextResponse,
    ) -> LLMTextResponse:
        """Обрабатывает ответ модели и продолжает tool-loop при необходимости."""
        ...


class LLMImageServiceProtocol(LLMServiceProtocol, Protocol):
    async def invoke(self, messages: str, images: list[str] | None = None) -> LLMImageResponse: ...

    async def _run_loop(
        self, messages: str, images: list[str] | None = None
    ) -> LLMImageResponse: ...
