from pydantic import BaseModel, TypeAdapter, ValidationError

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
        if response.output is None:
            return response, True

        try:
            validated = TypeAdapter(self.schema).validate_python(response.output)
        except ValidationError:
            return response, True

        response.output = validated.model_dump(mode="json")

        return response, False
