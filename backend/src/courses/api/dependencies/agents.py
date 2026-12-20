# pyright: reportArgumentType=false

from typing import Annotated

from uuid import UUID

from ddf.application.exceptions import NotFoundError
from fastapi import Depends
from langgraph.graph.state import CompiledStateGraph

from src.core import database
from src.courses.ai.external_agents import editor, interviewer, mentor
from src.courses.ai.generation import (
    CourseAgent,
    CourseAgentState,
    LessonAgent,
    LessonAgentState,
    ModuleAgent,
    ModuleAgentState,
    build_course_graph,
    build_lesson_graph,
    build_module_graph,
)
from src.courses.ai.prompts.interviewer import (
    COURSE_INTERVIEWER_PROMPT,
    LESSON_INTERVIEWER_PROMPT,
    MODULE_INTERVIEWER_PROMPT,
)
from src.courses.ai.tools import (
    generate_course_structure,
    generate_lesson_structure,
    generate_module_structure,
    send_course_for_generation,
    send_lesson_for_generation,
    send_module_for_generation,
)
from src.courses.infra.catalog.database.repos.lesson import SqlLessonRepository
from src.courses.infra.catalog.database.repos.module import SqlModuleRepository
from src.iam.dependencies import CurrentIdentity
from src.shared.dependencies.database import DBSession
from src.shared.domain.exceptions import ForbiddenError

from .repos import (
    ChatRepoDep,
    CourseRepoDep,
    CourseVersionRepoDep,
    VectorRepoDep,
)


def get_course_interviewer_agent(
    session: DBSession,
    repo: ChatRepoDep,
) -> interviewer.InterviewerAgent:
    return interviewer.InterviewerAgent(
        repo=repo,
        session=session,
        system_prompt=COURSE_INTERVIEWER_PROMPT,
        tools={
            "generate_course_structure": generate_course_structure,
            "send_course_for_generation": send_course_for_generation,
        },
        tool_limits={
            "generate_course_structure": 1,
            "send_course_for_generation": 1,
        },
    )


def get_module_interviewer_agent(
    session: DBSession,
    repo: ChatRepoDep,
) -> interviewer.InterviewerAgent:
    return interviewer.InterviewerAgent(
        repo=repo,
        session=session,
        system_prompt=MODULE_INTERVIEWER_PROMPT,
        tools={
            "generate_module_structure": generate_module_structure,
            "send_module_for_generation": send_module_for_generation,
        },
        tool_limits={
            "generate_module_structure": 1,
            "send_module_for_generation": 1,
        },
    )


def get_lesson_interviewer_agent(
    session: DBSession,
    repo: ChatRepoDep,
) -> interviewer.InterviewerAgent:
    return interviewer.InterviewerAgent(
        repo=repo,
        session=session,
        system_prompt=LESSON_INTERVIEWER_PROMPT,
        tools={
            "generate_lesson_structure": generate_lesson_structure,
            "send_lesson_for_generation": send_lesson_for_generation,
        },
        tool_limits={
            "generate_lesson_structure": 1,
            "send_lesson_for_generation": 1,
        },
    )


CourseInterviewerAgentDep = Annotated[
    interviewer.InterviewerAgent, Depends(get_course_interviewer_agent)
]
ModuleInterviewerAgentDep = Annotated[
    interviewer.InterviewerAgent, Depends(get_module_interviewer_agent)
]
LessonInterviewerAgentDep = Annotated[
    interviewer.InterviewerAgent, Depends(get_lesson_interviewer_agent)
]


def get_editor_agent(session: DBSession, repo: ChatRepoDep) -> editor.EditorAgent:
    return editor.EditorAgent(repo=repo, session=session)


async def get_mentor_agent(
    uid: UUID,
    session: DBSession,
    repo: ChatRepoDep,
    course_version_repo: CourseVersionRepoDep,
    identity: CurrentIdentity,
    vector_repo: VectorRepoDep,
) -> mentor.MentorAgent:
    settings = await course_version_repo.read_course_settings(uid)
    if settings is None:
        raise NotFoundError("Published course version not found")
    if not settings.mentor_enabled:
        raise ForbiddenError("AI mentor is disabled for this course")
    return mentor.MentorAgent(
        repo=repo,
        session=session,
        identity=identity,
        vector_repo=vector_repo,
    )


def get_lesson_agent(
    vector_repo: VectorRepoDep,
) -> CompiledStateGraph[LessonAgentState]:

    agent = LessonAgent(
        lesson_repo=SqlLessonRepository,
        vector_repo=vector_repo,
    )
    return build_lesson_graph(agent=agent, checkpointer=database.checkpointer)


LessonAgentDep = Annotated[CompiledStateGraph[LessonAgentState], Depends(get_lesson_agent)]


def get_module_agent(
    lesson_agent: LessonAgentDep,
) -> CompiledStateGraph[ModuleAgentState]:
    agent = ModuleAgent(
        module_repo=SqlModuleRepository,
        lesson_agent=lesson_agent,
    )
    return build_module_graph(agent=agent, checkpointer=database.checkpointer)


ModuleAgentDep = Annotated[CompiledStateGraph[ModuleAgentState], Depends(get_module_agent)]


def get_course_agent(
    session: DBSession,
    module_agent: ModuleAgentDep,
    course_repo: CourseRepoDep,
    version_repo: CourseVersionRepoDep,
) -> CompiledStateGraph[CourseAgentState]:
    agent = CourseAgent(
        session=session,
        module_agent=module_agent,
        course_repo=course_repo,
        version_repo=version_repo,
    )
    return build_course_graph(agent=agent, checkpointer=database.checkpointer)


CourseAgentDep = Annotated[CompiledStateGraph[CourseAgentState], Depends(get_course_agent)]


EditorAgentDep = Annotated[editor.EditorAgent, Depends(get_editor_agent)]

MentorAgentDep = Annotated[mentor.MentorAgent, Depends(get_mentor_agent)]
