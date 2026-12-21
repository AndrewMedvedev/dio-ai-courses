from typing import Any

import logging

from pydantic import BaseModel

from src.courses.ai.memory import RECALL_TOOL, assistant_text, count_tokens, document_view, terms
from src.llm_service import (
    BaseAgentMiddleware,
    LLMServiceProtocol,
    LLMTextResponse,
    LLMTextService,
    Messages,
    tool,
)

logger = logging.getLogger(__name__)
type History = list[dict[str, Any]]


class MemoryMiddleware(BaseAgentMiddleware):
    """Подготавливает контекст модели, сохраняя оригиналы в пределах одного invoke."""

    def __init__(self, *, context: str = "") -> None:
        self.context = context
        self.archive: dict[str, str] = {}
        self.views: dict[str, str | None] = {}
        self.words: set[str] = set()
        self.original: History = []
        self.prepared: History = []
        self.turn_start: int | None = None

        @tool(
            name=RECALL_TOOL,
            description="Прочитать оригинал по ID памяти. query=null — весь текст, иначе разделы.",
        )
        async def recall_memory(memory_id: str, query: str | None = None) -> str:
            text = self.archive.get(memory_id)
            if text is None:
                return "Нет такого материала в текущей памяти."
            if not query:
                return text
            return document_view(text, terms(query), memory_id, recall=True) or text

        self.recall = recall_memory

    async def before_agent(self, _service: LLMServiceProtocol, messages: Messages) -> Messages:
        self.archive.clear()
        self.views.clear()
        self.turn_start = None
        if not isinstance(messages, list) or not messages:
            return messages
        self.words = terms(str(messages[-1].get("content", "")))
        history = messages[:-1]
        if not history:
            return messages
        self._shorten_replies(history)
        self._prepare_outputs(history)
        return [*history, messages[-1]]

    def _shorten_replies(self, history: History) -> None:
        # Последний диалог нужен целиком для ответов вроде «да» или «продолжай».
        last_user = max((i for i, m in enumerate(history) if m.get("role") == "user"), default=0)
        for i in range(last_user):
            message = history[i]
            if message.get("role") != "assistant" or not self.words:
                continue
            content = assistant_text(message.get("content"))
            if not content or self.words.intersection(terms(content)):
                continue
            title = "Предыдущий вариант" if content.startswith("{") else content.partition("\n")[0]
            memory_id = f"H{i}"
            preview = f"{title} … [{RECALL_TOOL}: {memory_id}]"
            if len(preview) < len(content):
                self.archive[memory_id] = content
                history[i] = {"role": "assistant", "content": preview}

    def _document(self, output: str) -> str | None:
        if output not in self.views:
            memory_id = f"M{len(self.views) + 1}"
            view = document_view(output, self.words, memory_id)
            if view is not None and view != output:
                self.archive[memory_id] = output
            self.views[output] = view
        return self.views[output]

    def _prepare_outputs(self, messages: History) -> None:
        pending: set[str] = set()
        seen: dict[str, str] = {}
        for i, message in enumerate(messages):
            call_id = message.get("call_id")
            if not call_id:
                continue
            if message.get("type") == "function_call" and message.get("name") != RECALL_TOOL:
                pending.add(call_id)
            if message.get("type") != "function_call_output" or call_id not in pending:
                continue
            pending.remove(call_id)
            output = message.get("output")
            if not isinstance(output, str):
                continue
            view = self._document(output)
            if view is None:
                continue
            if output in seen:
                view = f"Тот же результат, что у вызова {seen[output]}."
            else:
                seen[output] = call_id
            if len(view) < len(output):
                messages[i] = {**message, "output": view}

    async def before_model(self, service: LLMServiceProtocol, messages: Messages) -> Messages:
        if not isinstance(service, LLMTextService) or not isinstance(messages, list):
            return messages
        if self.turn_start is None:
            self.turn_start = max(len(messages) - 1, 0)
        turn = messages[self.turn_start :]
        self._prepare_outputs(turn)
        if self.context:
            turn.insert(0, {"role": "user", "content": self.context})
        self.original = messages
        self.prepared = messages[: self.turn_start] + turn
        if self.archive:
            service.tools = {**(service.tools or {}), RECALL_TOOL: self.recall}
        elif service.tools:
            service.tools.pop(RECALL_TOOL, None)
        if logger.isEnabledFor(logging.DEBUG):
            logger.debug(
                "Context tokens: before=%d after=%d archived=%d",
                count_tokens(messages),
                count_tokens(self.prepared),
                len(self.archive),
            )
        return self.prepared

    async def after_model[T: BaseModel](self, _service: LLMServiceProtocol, response: T) -> T:
        if not isinstance(response, LLMTextResponse):
            return response
        size = len(self.prepared)
        if response.messages[:size] != self.prepared:
            logger.warning("LLM response does not include the expected input history")
            return response
        response.messages = self.original + response.messages[size:]
        return response
