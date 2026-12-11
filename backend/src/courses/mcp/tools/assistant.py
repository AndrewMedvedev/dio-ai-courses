# pyright: reportArgumentType=false

from __future__ import annotations

from dataclasses import asdict
from uuid import UUID

from fastmcp.tools import tool

from src.courses.ai.schemas.contexts import (
    Context,
)
from src.courses.api.dependencies.agents import (
    EditorAgentDep,
    MentorAgentDep,
)
from src.courses.application.conversations.dtos import (
    ChatDTO,
    EditorChatDTO,
    MentorChatDTO,
)
from src.iam.dependencies.identity import CurrentIdentity
from src.mcp.annotations import READ_ONLY


@tool(annotations=READ_ONLY, tags={"assistants"})
async def chat_with_editor(
    uid: UUID,
    request: EditorChatDTO,
    agent: EditorAgentDep,
    identity: CurrentIdentity,
) -> ChatDTO:
    result = await agent.call_agent(
        context=Context(
            course_id=uid,
            organization_id=identity.organization_id,
            user_id=identity.id,
            prompt=request.content,
        ),
        chat=request,
    )

    return ChatDTO(
        chat_id=request.chat_id,
        role="assistant",
        content=asdict(result),
    )

@tool(annotations=READ_ONLY, tags={"assistants"})
async def chat_with_mentor(
    uid: UUID,
    request: MentorChatDTO,
    agent: MentorAgentDep,
    identity: CurrentIdentity,
) -> ChatDTO:
    result = await agent.call_agent(
        chat=request,
        context=Context(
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
