import logging
from collections.abc import Awaitable, Callable

from src.llm_service import (
    BaseAgentMiddleware,
    LLMServiceProtocol,
    LLMTextService,
    LLMTextServiceProtocol,
    Messages,
    StructuredTool,
)
from src.llm_service.schemas import ToolCallParsed

logger = logging.getLogger(__name__)


class ToolCallLimitMiddleware(BaseAgentMiddleware):
    def __init__(self, tool_limits: dict[str, int]) -> None:
        self.tool_limits = dict(tool_limits)

    async def before_model(self, service: LLMServiceProtocol, messages: Messages) -> Messages:
        if isinstance(service, LLMTextService) and service.tools:
            service.tools = {
                name: tool
                for name, tool in service.tools.items()
                if self.tool_limits.get(name, 1) > 0
            }
        return messages

    async def wrap_tool_call(
        self,
        service: LLMTextServiceProtocol,
        tool: ToolCallParsed,
        handler: Callable[[ToolCallParsed], Awaitable[dict]],
    ) -> dict:
        if tool.name not in self.tool_limits:
            return await super().wrap_tool_call(service, tool, handler)
        if self.tool_limits[tool.name] <= 0:
            logger.info("The tool %s call has reached the limit", tool.name)
            return StructuredTool.to_tool_result(
                call_id=tool.call_id,
                result={"error": f"Лимит {tool.name} исчерпан. Не повторяй вызов."},
            )
        # Параллельные вызовы должны видеть занятую попытку до первого await.
        self.tool_limits[tool.name] -= 1
        return await handler(tool)
