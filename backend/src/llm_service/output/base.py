from typing import Protocol

from src.llm_service.schemas import (
    LLMTextRequest,
    LLMTextResponse,
)


class OutputStrategy(Protocol):
    def prepare(
        self,
        request: LLMTextRequest,
    ) -> None:
        """Настроить запрос для структурированного ответа."""

    def process(
        self,
        response: LLMTextResponse,
    ) -> tuple[LLMTextResponse, bool]:
        """Вернуть ответ и признак необходимости продолжения."""
        ...
