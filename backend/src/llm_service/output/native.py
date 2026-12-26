from pydantic import BaseModel, TypeAdapter, ValidationError

from src.llm_service.dataclasses import StructuredTool
from src.llm_service.schemas import LLMTextRequest, LLMTextResponse

from .base import OutputStrategy


class NativeOutputStrategy(OutputStrategy):
    def __init__(self, schema: type[BaseModel]):
        self.schema = schema

    def prepare(
        self,
        request: LLMTextRequest,
    ) -> None:
        request.format_schema(self.schema)

    def process(self, response: LLMTextResponse) -> tuple[LLMTextResponse, bool]:
        if response.tool_calls:
            return response, False

        if response.output is None:
            response.messages.append(
                {
                    "role": "user",
                    "content": "Нет структурированного результата. Верни ответ по заданной схеме.",
                }
            )
            return response, True

        try:
            validated = TypeAdapter(self.schema).validate_python(response.output)
        except ValidationError as exc:
            feedback = StructuredTool.format_error(
                {"error": "invalid_output", "issues": StructuredTool.validation_issues(exc)},
                prefix="Исправь указанные поля и верни полный результат по схеме. ",
            )
            response.messages.append({"role": "user", "content": feedback})
            return response, True

        response.output = validated.model_dump(mode="json")

        return response, False
