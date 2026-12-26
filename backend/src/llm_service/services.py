# pyright: reportOptionalSubscript=false, reportArgumentType=false, reportGeneralTypeIssues=false, reportOptionalIterable=false
from typing import Any, Literal

import logging
from abc import ABC, abstractmethod
from asyncio import Semaphore, gather
from collections.abc import Awaitable, Callable, Sequence
from functools import wraps

from pydantic import BaseModel, ValidationError

from src.llm_service.output import OutputStrategy
from src.shared.infra.services import SrvBaseClient

from .dataclasses import MAX_JSON_ERROR_LENGTH, StructuredTool
from .middleware import BaseAgentMiddleware
from .protocols import LLMServiceProtocol
from .schemas import (
    LLMImageRequest,
    LLMImageResponse,
    LLMTextRequest,
    LLMTextResponse,
    Runtime,
    ToolCallParsed,
)

logger = logging.getLogger(__name__)


def execute_once_per_loop[ResponseT: BaseModel](
    func: Callable[..., Awaitable[ResponseT]],
) -> Callable[..., Awaitable[ResponseT]]:

    @wraps(func)
    async def wrapper(
        self: LLMServiceProtocol,
        messages: list[dict[str, Any]] | str,
        *args,
        **kwargs,
    ) -> ResponseT:
        for middleware in self.middlewares:
            messages = await middleware.before_agent(self, messages)
        response = await func(self, messages, *args, **kwargs)
        for middleware in self.middlewares:
            response = await middleware.after_agent(self, response)
        return response

    return wrapper


def execute_each_invoke[ResponseT: BaseModel](
    func: Callable[..., Awaitable[ResponseT,]],
) -> Callable[..., Awaitable[ResponseT]]:
    @wraps(func)
    async def wrapper(
        self: LLMServiceProtocol,
        messages: list[dict[str, Any]] | str,
        *args,
        **kwargs,
    ) -> ResponseT:
        for middleware in self.middlewares:
            messages = await middleware.before_model(self, messages)
        result = await func(self, messages, *args, **kwargs)
        for mw in self.middlewares:
            result = await mw.after_model(self, result)
        return await self._process_response(result, *args, **kwargs)

    return wrapper


class BaseLLMService[RequestT: BaseModel, ResponseT: BaseModel](ABC):
    response_model: type[ResponseT]

    def __init__(
        self,
        client: SrvBaseClient,
        middlewares: Sequence[BaseAgentMiddleware] | None = None,
        runtime: Runtime | None = None,
        model: str | None = None,
    ) -> None:
        self._client = client
        self.middlewares = middlewares if middlewares is not None else []
        self.runtime = runtime
        self.model = model

    async def _send_request(self, request: RequestT, path: str) -> ResponseT:
        async with self._client._get_token_session() as session:  # noqa: SLF001
            response = await session.post(
                url=path,
                json=request.model_dump(exclude_none=True),
            )
            response.raise_for_status()

            return self.response_model.model_validate(await response.json())

    @abstractmethod
    async def _run_loop(self, *args, **kwargs) -> ResponseT: ...

    async def _process_response(self, response: ResponseT, *args, **kwargs) -> ResponseT:  # noqa: ARG002
        return response


class LLMTextService(BaseLLMService[LLMTextRequest, LLMTextResponse]):
    response_model = LLMTextResponse

    def __init__(
        self,
        client: SrvBaseClient,
        model: str | None = None,
        system_prompt: str | None = None,
        tools: dict[str, StructuredTool] | None = None,
        output_strategy: OutputStrategy | None = None,
        middlewares: Sequence[BaseAgentMiddleware] | None = None,
        reasoning: Literal["low", "medium", "high"] | None = None,
        temperature: float | None = None,
        runtime: Runtime | None = None,
        max_parallel: int = 4,
    ) -> None:
        if temperature is not None and not 0 <= temperature <= 1:
            raise ValueError(f"temperature must be in [0, 1], got {temperature}")
        if max_parallel < 1:
            raise ValueError(f"max_parallel must be >= 1, got {max_parallel}")
        super().__init__(
            client=client,
            runtime=runtime,
            middlewares=middlewares,
            model=model,
        )
        self.system_prompt = system_prompt
        self.tools = tools
        self.output_strategy = output_strategy
        self.reasoning: Literal["low", "medium", "high"] | None = reasoning
        self.temperature = temperature
        self.semaphore = Semaphore(max_parallel)

    @execute_once_per_loop
    async def invoke(
        self,
        messages: list[dict[str, Any]],
    ) -> LLMTextResponse:
        return await self._run_loop(messages=messages)

    @execute_each_invoke
    async def _run_loop(
        self,
        messages: list[dict[str, Any]],
    ) -> LLMTextResponse:

        request = LLMTextRequest(
            input=messages,
            tools=[tool.to_tool_params() for tool in self.tools.values()] if self.tools else None,
            instructions=self.system_prompt,
            reasoning=self.reasoning,
            temperature=self.temperature,
        )

        if self.output_strategy is not None:
            self.output_strategy.prepare(request)

        if self.runtime is not None:
            self.runtime.messages = list(messages)

        return await self._send_request(
            request=request,
            path=("/api/v1/responses/text" + (f"?model={self.model}" if self.model else "")),
        )

    async def _process_response(
        self,
        response: LLMTextResponse,
    ) -> LLMTextResponse:

        retry = False

        if self.output_strategy is not None:
            response, retry = self.output_strategy.process(response)

        if response.tool_calls:
            handler = self._build_tool_call_handler()

            tool_results = await gather(*(handler(call) for call in response.tool_calls))

            return await self._run_loop(
                messages=[
                    *response.messages,
                    *tool_results,
                ]
            )

        if retry:
            return await self._run_loop(messages=response.messages)

        return response

    def _build_tool_call_handler(self) -> Callable[[ToolCallParsed], Awaitable[dict]]:
        async def base_handler(tool: ToolCallParsed) -> dict:

            return await self._process_tool(tool)

        handler: Callable[[ToolCallParsed], Awaitable[dict]] = base_handler
        for middleware in reversed(self.middlewares):
            handler = self._wrap_with(middleware, handler)
        return handler

    def _wrap_with(
        self,
        middleware: BaseAgentMiddleware,
        next_handler: Callable[[ToolCallParsed], Awaitable[dict]],
    ) -> Callable[[ToolCallParsed], Awaitable[dict]]:

        async def wrapped(tool: ToolCallParsed) -> dict:

            return await middleware.wrap_tool_call(self, tool, next_handler)

        return wrapped

    async def _process_tool(self, tool: ToolCallParsed) -> dict:

        logger.info("tool call %s", tool.name)

        if tool.arguments_error:
            return StructuredTool.to_tool_result(
                call_id=tool.call_id,
                result={
                    "error": "invalid_json",
                    "tool": tool.name,
                    "message": tool.arguments_error[:MAX_JSON_ERROR_LENGTH],
                },
            )

        callable_func = (self.tools or {}).get(tool.name)
        if callable_func is None:
            logger.warning(
                "Unknown tool requested: name=%s, call_id=%s",
                tool.name,
                tool.call_id,
            )
            return StructuredTool.to_tool_result(
                call_id=tool.call_id,
                result={
                    "error": "unknown_tool",
                    "tool": tool.name,
                    "available_tools": list(self.tools or {}),
                },
            )
        async with self.semaphore:
            try:
                result = await callable_func.run_tool(
                    raw_args=tool.arguments, runtime=self.runtime
                )
                return callable_func.to_tool_result(call_id=tool.call_id, result=result)

            except ValidationError as exc:
                logger.exception(
                    "Tool validation failed: name=%s, call_id=%s", tool.name, tool.call_id
                )
                error = {
                    "error": "validation_error",
                    "tool": tool.name,
                    "issues": StructuredTool.validation_issues(exc),
                }
            except Exception as exc:
                logger.exception(
                    "Tool execution failed: name=%s, call_id=%s", tool.name, tool.call_id
                )
                error = {
                    "error": "tool_execution_failed",
                    "tool": tool.name,
                    "type": type(exc).__name__,
                    "message": "Вызов завершился ошибкой. Не считай это пустым результатом.",
                }

            return StructuredTool.to_tool_result(call_id=tool.call_id, result=error)


class LLMImageService(BaseLLMService[LLMImageRequest, LLMImageResponse]):
    response_model = LLMImageResponse

    def __init__(
        self,
        client: SrvBaseClient,
        model: str | None = None,
        middlewares: Sequence[BaseAgentMiddleware] | None = None,
        runtime: Runtime | None = None,
    ) -> None:
        super().__init__(client=client, runtime=runtime, middlewares=middlewares)
        self.model = model

    @execute_once_per_loop
    async def invoke(
        self,
        messages: str,
        images: list[str] | None = None,
    ) -> LLMImageResponse:
        return await self._run_loop(messages=messages, images=images)

    @execute_each_invoke
    async def _run_loop(
        self,
        messages: str,
        images: list[str] | None = None,
    ) -> LLMImageResponse:
        request = LLMImageRequest(image=images, prompt=str(messages))
        if self.runtime is not None:
            self.runtime.messages = messages
        return await self._send_request(
            request=request,
            path=f"/api/v1/responses/image{f'?model={self.model}' if self.model is not None else ''}",  # noqa: E501
        )
