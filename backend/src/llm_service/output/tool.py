from openai.types.responses import FunctionToolParam
from pydantic import BaseModel, TypeAdapter, ValidationError

from src.llm_service.dataclasses import MAX_JSON_ERROR_LENGTH, StructuredTool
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
                    """
                    When the task is complete, call submit_final_result exactly once
                    with the complete structured result.
                    Use the function parameter schema as the authoritative definition
                    of field names, data types and nesting.
                    Pass arrays as native arrays and objects as native objects.
                    Never encode arrays or objects as JSON strings.
                    Use strings only for parameters whose schema type is string.
                    Do not split the result across multiple calls.
                    Do not call other tools in the same response.
                    If validation fails, correct the reported structural errors while
                    preserving the original content and all valid elements.
                    Do not shorten, simplify or remove content to resolve formatting errors.
                    """,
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
                    "content": (
                        f"Call {self.TOOL_NAME} once with the complete result. "
                        "Do not return the result as plain text."
                    ),
                }
            )
            return response, True

        if ordinary_calls:
            for call in final_calls:
                response.messages.append(
                    StructuredTool.to_tool_result(
                        call.call_id,
                        {
                            "error": "premature_final_result",
                            "message": "Дождись результатов инструментов и отправь итог отдельно.",
                        },
                    )
                )

            response.tool_calls = ordinary_calls
            return response, False

        return self._process_final_calls(response)

    def _process_final_calls(self, response: LLMTextResponse) -> tuple[LLMTextResponse, bool]:
        final_calls = response.tool_calls
        valid_results = []
        errors = {}

        for call in final_calls:
            if call.arguments_error:
                errors[call.call_id] = {
                    "error": "invalid_json",
                    "message": call.arguments_error[:MAX_JSON_ERROR_LENGTH],
                }
                continue

            try:
                result = self.adapter.validate_python(call.arguments)
            except ValidationError as exc:
                errors[call.call_id] = {
                    "error": "invalid_final_result",
                    "issues": StructuredTool.validation_issues(exc),
                }
            except ValueError:
                errors[call.call_id] = {
                    "error": "invalid_final_result",
                    "message": "Проверь типы и формат полей результата по схеме.",
                }
            else:
                valid_results.append((call, result))

        response.tool_calls = []

        if valid_results:
            accepted_call, result = valid_results[0]

            if all(value == result for _, value in valid_results):
                response.output = result

                for call in final_calls:
                    message = (
                        "Final result accepted."
                        if call.call_id == accepted_call.call_id
                        else "Ignored additional final result."
                    )
                    response.messages.append(StructuredTool.to_tool_result(call.call_id, message))

                return response, False

        for call in final_calls:
            error = errors.get(
                call.call_id,
                {
                    "error": "conflicting_final_results",
                    "message": "Получены разные результаты. Передай один полный результат.",
                },
            )
            response.messages.append(StructuredTool.to_tool_result(call.call_id, error))

        return response, True
