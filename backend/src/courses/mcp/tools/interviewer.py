# pyright: reportArgumentType=false

from __future__ import annotations

from uuid import UUID

from fastmcp.tools import tool

from src.courses.ai.schemas.contexts import (
    CourseGenerationContext,
    GenerationContext,
)
from src.courses.api.dependencies.agents import (
    CourseInterviewerAgentDep,
    LessonInterviewerAgentDep,
    ModuleInterviewerAgentDep,
)
from src.courses.application.conversations import ModuleGenerationChatDTO
from src.courses.application.conversations.dtos import (
    ChatDTO,
    CourseGenerationChatDTO,
    LessonGenerationChatDTO,
)
from src.courses.domain.permissions.courses import CREATE
from src.iam.application.policies import authorize
from src.iam.dependencies.identity import CurrentIdentity
from src.mcp.annotations import READ_ONLY


@tool(annotations=READ_ONLY, tags={"interviewers"})
async def chat_with_course_interviewer(
    uid: UUID,
    request: CourseGenerationChatDTO,
    agent: CourseInterviewerAgentDep,
    identity: CurrentIdentity,
) -> ChatDTO:
    authorize(identity, CREATE)
    result = await agent.call_agent(
        chat_id=request.chat_id,
        context=CourseGenerationContext(
            settings=request.settings,
            course_id=uid,
            organization_id=identity.organization_id,
            user_id=identity.id,
            prompt=request.content,
        ),
    )

    return ChatDTO(
        chat_id=request.chat_id,
        role="assistant",
        content=result,
    )


@tool(annotations=READ_ONLY, tags={"interviewers"})
async def chat_with_module_interviewer(
    uid: UUID,
    request: ModuleGenerationChatDTO,
    agent: ModuleInterviewerAgentDep,
    identity: CurrentIdentity,
) -> ModuleGenerationChatDTO:
    result = await agent.call_agent(
        chat_id=request.chat_id,
        context=GenerationContext(
            course_id=uid,
            organization_id=identity.organization_id,
            user_id=identity.id,
            prompt=request.content,
            position=request.position,
        ),
    )

    return ModuleGenerationChatDTO(
        chat_id=request.chat_id,
        role="assistant",
        content=result,
        position=request.position,
    )


@tool(annotations=READ_ONLY, tags={"interviewers"})
async def chat_with_lesson_interviewer(
    uid: UUID,
    request: LessonGenerationChatDTO,
    agent: LessonInterviewerAgentDep,
    identity: CurrentIdentity,
) -> LessonGenerationChatDTO:
    result = await agent.call_agent(
        chat_id=request.chat_id,
        context=GenerationContext(
            course_id=uid,
            organization_id=identity.organization_id,
            user_id=identity.id,
            prompt=request.content,
            module_id=request.module_id,
            position=request.position,
        ),
    )

    return LessonGenerationChatDTO(
        chat_id=request.chat_id,
        role="assistant",
        content=result,
        module_id=request.module_id,
        position=request.position,
    )
