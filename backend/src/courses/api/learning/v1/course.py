from typing import Annotated

from uuid import UUID

from ddf.application.dtos import CursorPagination, Page
from ddf.application.exceptions import NotFoundError
from fastapi import APIRouter, Depends, Query, status

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.learning.course_progress import (
    CreateCourseProgressDep,
    GetMemberDep,
    UpdateCourseProgressDep,
)
from src.courses.api.dependencies.repos import (
    CourseProgressRepoDep,
    get_course_repo,
    get_module_repo,
)
from src.courses.api.dependencies.services import get_progress
from src.courses.application.catalog.dtos.basic import StudentLearningProgramDTO
from src.courses.application.catalog.repos.course import CourseRepository
from src.courses.application.catalog.repos.module import ModuleRepository
from src.courses.application.learning.dtos.progress import (
    CourseProgressResponse,
)
from src.courses.domain.permissions.courses import READ, UPDATE
from src.iam.application.dtos import Identity
from src.iam.dependencies import get_current_identity

router = APIRouter(tags=["Course Learning Progress"])
learning_router = APIRouter(tags=["Student Learning Program"])


@learning_router.get(
    "/courses/{uid}/learning",
    summary="Получить закреплённую программу обучения",
    dependencies=[Depends(check_access(READ, get_course_repo))],
)
async def read_learning_program(
    member: GetMemberDep,
    identity: Annotated[Identity, Depends(get_current_identity)],
    course_repo: Annotated[CourseRepository, Depends(get_course_repo)],
    module_repo: Annotated[ModuleRepository, Depends(get_module_repo)],
) -> StudentLearningProgramDTO:
    if member.course_version_id is None:
        raise NotFoundError("Student program is not assigned")
    program = await course_repo.get_student_learning_program(
        member_id=member.id,
        user_id=identity.id,
        course_id=member.course_id,
        course_version_id=member.course_version_id,
    )
    if program is None:
        raise NotFoundError("Pinned student program not found")
    program.modules = await module_repo.select_learning_structure_by_version(
        member.course_version_id
    )
    return program


@router.post(
    "/courses/{uid}",  # noqa: FAST003
    summary="Создать прогресс курса",
    description=(
        "Создаёт запись прогресса текущего ученика по указанному курсу. "
        "Если прогресс уже существует, возвращает ошибку."
    ),
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(check_access(READ, get_course_repo))],
)
async def create_course(progress: CreateCourseProgressDep) -> CourseProgressResponse:
    return progress


@router.get(
    "/courses/{uid}",
    summary="Получить прогресс курса",
    description="Возвращает сохранённую запись прогресса текущего ученика по указанному курсу.",
    dependencies=[Depends(check_access(READ, get_course_repo))],
)
async def read_course_progress(
    member: GetMemberDep,
    repo: CourseProgressRepoDep,
) -> CourseProgressResponse:
    result = await get_progress(
        member_id=member.id,
        resource_id=member.course_id,
        repo=repo,
    )
    return CourseProgressResponse.model_validate(result)


@router.patch(
    "/courses/{uid}",  # noqa: FAST003
    summary="Пересчитать прогресс курса",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_access(READ, get_course_repo))],
)
async def update_course_progress(progress: UpdateCourseProgressDep) -> CourseProgressResponse:
    return progress


@router.get(
    "/courses/{uid}/students",
    summary="Получить прогресс учеников курса",
    description="Возвращает сохранённые записи прогресса всех учеников курса. Доступно автору и преподавателям этого курса.",
    dependencies=[Depends(check_access(UPDATE, get_course_repo))],
)
async def get_course_students_progress(
    uid: UUID,
    repo: CourseProgressRepoDep,
    pagination: Annotated[CursorPagination, Query()],
) -> Page[CourseProgressResponse]:
    result = await repo.find_by_course(uid, pagination)
    return result.map(CourseProgressResponse.model_validate)
