from openai.types.responses import FunctionToolParam
from pydantic import BaseModel, TypeAdapter, ValidationError

from src.llm_service.dataclasses import StructuredTool
from src.llm_service.schemas import LLMTextRequest, LLMTextResponse
from src.llm_service.strict_schema import to_strict_json_schema

from .base import OutputStrategy


class ToolOutputStrategy(OutputStrategy):
    TOOL_NAME = "submit_final_result"

    def __init__(self, schema: type[BaseModel] | TypeAdapter):
        self.schema = schema
        self.adapter = TypeAdapter(schema)

    def prepare(self, request: LLMTextRequest) -> None:
        tool = FunctionToolParam(
            type="function",
            name=self.TOOL_NAME,
            description="Submit the final structured result and finish the task.",
            strict=True,
            parameters=to_strict_json_schema(self.adapter),
        )

        request.tools = [
            *(request.tools or []),
            tool,
        ]

        request.instructions = "\n\n".join(
            filter(
                None,
                [
                    request.instructions,
                    f"Finish by calling {self.TOOL_NAME} exactly once, on its own, after "
                    "receiving all other tool results. Its arguments must match the schema.",
                ],
            )
        )

    def process(self, response: LLMTextResponse) -> tuple[LLMTextResponse, bool]:
        final_calls = [call for call in response.tool_calls if call.name == self.TOOL_NAME]

        ordinary_calls = [call for call in response.tool_calls if call.name != self.TOOL_NAME]

        if not final_calls:
            if ordinary_calls:
                return response, False

            response.messages.append(
                {
                    "role": "user",
                    "content": (f"Call {self.TOOL_NAME} to submit the final structured result."),
                }
            )
            return response, True

        feedback = []

        if len(final_calls) != 1 or ordinary_calls:
            for call in final_calls:
                feedback.extend(
                    StructuredTool.to_tool_result(
                        call.call_id,
                        {"error": ("Submit exactly one final result without other tool calls.")},
                    )
                )

        else:
            call = final_calls[0]

            try:
                validated = self.adapter.validate_python(call.arguments)

            except (ValidationError, ValueError) as exc:
                feedback.append(
                    StructuredTool.to_tool_result(
                        call.call_id,
                        {"error": str(exc)},
                    )
                )

            else:
                response.output = validated

                response.messages.append(
                    StructuredTool.to_tool_result(
                        call.call_id,
                        "Final result accepted.",
                    )
                )

                response.tool_calls = []
                return response, False

        response.messages.extend(feedback)

        # Оставляем только обычные инструменты.
        # Финальные вызовы уже обработаны стратегией.
        response.tool_calls = ordinary_calls

        return response, not ordinary_calls
