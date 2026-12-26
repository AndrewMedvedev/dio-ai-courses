from typing import Any

import json
import logging
from collections.abc import Awaitable, Callable

from src.llm_service import (
    BaseAgentMiddleware,
    LLMTextServiceProtocol,
    StructuredTool,
)
from src.llm_service.schemas import ToolCallParsed

logger = logging.getLogger(__name__)


class ToolCallLimitMiddleware(BaseAgentMiddleware):
    def __init__(self, tool_limits: dict[str, int]) -> None:
        self.tool_limits = dict(tool_limits)
        self.had_error_or_limit = False

    @staticmethod
    def _is_tool_error(result: dict[str, Any]) -> bool:
        output = result.get("output")
        if not isinstance(output, str):
            return False
        try:
            parsed = json.loads(output)
        except json.JSONDecodeError, TypeError:
            return False
        return isinstance(parsed, dict) and "error" in parsed

    async def wrap_tool_call(
        self,
        service: LLMTextServiceProtocol,  # noqa: ARG002
        tool: ToolCallParsed,
        handler: Callable[[ToolCallParsed], Awaitable[dict]],
    ) -> dict:
        if tool.name not in self.tool_limits:
            return await handler(tool)

        if self.tool_limits[tool.name] <= 0:
            self.had_error_or_limit = True

            logger.info("Tool call limit reached: %s", tool.name)

            return StructuredTool.to_tool_result(
                call_id=tool.call_id,
                result={
                    "error": "tool_limit_exceeded",
                    "tool": tool.name,
                    "message": (
                        "Лимит вызовов исчерпан. Не вызывай этот инструмент повторно. "
                        "Используй уже полученные данные или другие доступные инструменты."
                    ),
                },
            )

        self.tool_limits[tool.name] -= 1

        result = await handler(tool)

        if self._is_tool_error(result):
            self.had_error_or_limit = True

        return result
