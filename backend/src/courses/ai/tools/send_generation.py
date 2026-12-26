from src.courses.ai.prompts.tools import (
    SEND_COURSE_FOR_GENERATION_DESCRIPTION,
    SEND_LESSON_FOR_GENERATION_DESCRIPTION,
    SEND_MODULE_FOR_GENERATION_DESCRIPTION,
    CourseGenerationInput,
    GenerationInput,
)
from src.courses.ai.schemas.contexts import Context, GenerationContext, GenerationToolState
from src.courses.ai.tools.helpers.generation import enqueue_generation
from src.llm_service import StateRuntime, tool


@tool(
    name="send_course_for_generation",
    description=SEND_COURSE_FOR_GENERATION_DESCRIPTION,
)
async def send_course_for_generation(
    schema: CourseGenerationInput,
    runtime: StateRuntime[GenerationContext, GenerationToolState],
) -> str:
    context = Context(
        user_id=runtime.context.user_id,
        course_version_id=runtime.context.course_version_id,
        organization_id=runtime.context.organization_id,
        prompt=schema.prompt,
    )
    from src.courses.infra.catalog.tasks import generate_course  # noqa: PLC0415

    async with enqueue_generation(runtime, "course-generation") as task_id:
        await generate_course.kicker().with_task_id(task_id).kiq(context=context)  # pyright: ignore[reportCallIssue]
    return f"Курс поставлен в очередь на генерацию, task_id={task_id}, ,больше не вызывай никакие инструменты, заверши чат."  # noqa: E501


@tool(
    name="send_module_for_generation",
    description=SEND_MODULE_FOR_GENERATION_DESCRIPTION,
)
async def send_module_for_generation(
    structure: GenerationInput,
    runtime: StateRuntime[GenerationContext, GenerationToolState],
) -> str:
    from src.courses.infra.catalog.tasks import generate_module  # noqa: PLC0415

    async with enqueue_generation(runtime, "module-generation") as task_id:
        await (
            generate_module.kicker()
            .with_task_id(task_id)
            .kiq(  # pyright: ignore[reportCallIssue]
                context=runtime.context,
                audience_description=structure.audience_description,
                learning_objectives=structure.learning_objectives,
                description=structure.description,
            )
        )
    return f"Модуль поставлен в очередь на генерацию, task_id={task_id}, ,больше не вызывай никакие инструменты, заверши чат."  # noqa: E501


@tool(
    name="send_lesson_for_generation",
    description=SEND_LESSON_FOR_GENERATION_DESCRIPTION,
)
async def send_lesson_for_generation(
    structure: GenerationInput,
    runtime: StateRuntime[GenerationContext, GenerationToolState],
) -> str:
    from src.courses.infra.catalog.tasks import generate_lesson  # noqa: PLC0415

    async with enqueue_generation(runtime, "lesson-generation") as task_id:
        await (
            generate_lesson.kicker()
            .with_task_id(task_id)
            .kiq(  # pyright: ignore[reportCallIssue]
                context=runtime.context,
                audience_description=structure.audience_description,
                learning_objectives=structure.learning_objectives,
                description=structure.description,
            )
        )
    return f"Урок поставлен в очередь на генерацию, task_id={task_id},   больше не вызывай никакие инструменты, заверши чат."  # noqa: E501
