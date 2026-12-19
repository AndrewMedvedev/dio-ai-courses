# pyright: reportAssignmentType=false

import logging

from src.courses.ai.prompts.generation.content_blocks import THEORIST_CONFIG
from src.courses.ai.schemas.contexts import Context
from src.courses.application.catalog.dtos import (
    AnyContentBlock,
    ImageBlock,
)
from src.courses.domain.catalog.enums import (
    ContentType,
)
from src.courses.infra.services import course_client
from src.llm_service import (
    BaseAgentMiddleware,
    LLMImageService,
    LLMTextResponse,
    LLMTextService,
)
from src.llm_service.output import ToolOutputStrategy
from src.llm_service.schemas import Runtime

logger = logging.getLogger(__name__)


async def generate_image(
    context: Context,
    prompt: str,
    images: list[str] | None = None,
    middlewares: list[BaseAgentMiddleware] | None = None,
    runtime: Runtime | None = None,
) -> ImageBlock:
    agent = LLMImageService(
        client=course_client,
        runtime=runtime or Runtime(context=context, state=course_client),
        middlewares=[
            *(middlewares or []),
        ],
    )
    result = await agent.invoke(messages=prompt, images=images)
    return ImageBlock(image_id=result.image)


async def generate_text(
    content_type: ContentType,
    context: Context,
    prompt: str,
    middlewares: list[BaseAgentMiddleware] | None = None,
    runtime: Runtime | None = None,
    *,
    source_urls: tuple[str, ...] = (),
) -> AnyContentBlock:
    content_config = THEORIST_CONFIG.get(content_type, {})
    agent = LLMTextService(
        client=course_client,
        runtime=runtime or Runtime(context=context, state=course_client),
        system_prompt=content_config.get("system_prompt"),
        middlewares=[
            *(middlewares or []),
        ],
        output_strategy=ToolOutputStrategy(content_config["response_format"]),
    )

    response: LLMTextResponse[AnyContentBlock] = await agent.invoke(
        messages=[{"role": "user", "content": prompt}],
    )
    result = response.output
    if result is None:
        raise ValueError
    result.content_type = content_type
    result.sources = list(dict.fromkeys(url for url in result.sources if url in source_urls))
    return result


async def call_theory_agent(
    content_type: ContentType,
    context: Context,
    prompt: str,
    *,
    source_urls: tuple[str, ...] = (),
) -> AnyContentBlock:
    """Вызывает агента для генерации образовательного контента

    :param content_type: Тип контент блока, который нужно сгенерировать.
    :param prompt: Детальный промпт для генерации контента.
    :param context: Контекстные данные преподавателя.
    :param source_urls: Явно переданные URL источников для текстового блока.
    :returns: Сгенерированный контент блок заданного типа.
    """

    logger.info("Calling theory agent for content type `%s`  ...'", content_type.value)
    if content_type == ContentType.IMAGE:
        return await generate_image(
            context=context,
            prompt=prompt,
        )
    return await generate_text(
        content_type=content_type,
        context=context,
        prompt=prompt,
        source_urls=source_urls,
    )
