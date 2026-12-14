from typing import Annotated

from uuid import UUID

from ddf.application.dtos import CursorPagination, Page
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
)
from src.courses.api.dependencies.services import get_progress
from src.courses.application.learning.dtos.progress import (
    CourseProgressResponse,
)
from src.courses.domain.permissions.courses import READ, UPDATE

router = APIRouter(tags=["Course Learning Progress"])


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
