from uuid import UUID

from ddf.application.exceptions import NotFoundError
from fastapi import APIRouter, Depends, status

from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.assessment.assignment import (
    change_status,
    create,
    create_revision,
)
from src.courses.api.dependencies.repos import (
    AssignmentRepoDep,
    CourseRepoDep,
    CourseVersionRepoDep,
    LessonRepoDep,
    MemberRepoDep,
    ModuleRepoDep,
    UnitRepoDep,
    VersionRepoDep,
    get_course_repo,
    get_unit_repo,
)
from src.courses.application.assessment.dtos.assignment import (
    AssignmentResponse,
    CreateAssignmentDTO,
    CreateAssignmentRevisionDTO,
    CreateAssignmentVersionResponse,
)
from src.courses.application.enrollment.access import course_access
from src.courses.domain.assessment.enums import AssignmentStatus, UnitType
from src.courses.domain.permissions.courses import UPDATE
from src.iam.dependencies.identity import CurrentIdentity
from src.shared.dependencies import DBSession

router = APIRouter(
    prefix="/assignments",
    tags=["Assignments"],
    dependencies=[],
)


@router.post(
    "/{uid}/versions/{version_id}/type/{unit_type}/unit/{unit_id}",
    status_code=status.HTTP_201_CREATED,
    summary="Создать черновик задания",
    dependencies=[Depends(check_access(UPDATE, get_course_repo))],
)
async def create_assignment(
    uid: UUID,
    unit_id: UUID,
    unit_type: UnitType,
    dto: CreateAssignmentDTO,
    version_id: UUID,
    assignment_repo: AssignmentRepoDep,
    version_repo: VersionRepoDep,
    course_repo: CourseRepoDep,
    program_repo: CourseVersionRepoDep,
    module_repo: ModuleRepoDep,
    lesson_repo: LessonRepoDep,
    session: DBSession,
) -> CreateAssignmentVersionResponse:
    if unit_type is UnitType.COURSE:
        unit_repo = course_repo
    elif unit_type is UnitType.MODULE:
        unit_repo = module_repo
    else:
        unit_repo = lesson_repo
    return await create(
        course_id=uid,
        version_id=version_id,
        unit_id=unit_id,
        unit_type=unit_type,
        dto=dto,
        course_repo=course_repo,
        program_repo=program_repo,
        unit_repo=unit_repo,
        version_repo=version_repo,
        assignment_repo=assignment_repo,
        session=session,
    )


@router.post("/{assignment_id}/versions", status_code=status.HTTP_201_CREATED)
async def create_assignment_revision(
    assignment_id: UUID,
    dto: CreateAssignmentRevisionDTO,
    assignment_repo: AssignmentRepoDep,
    version_repo: VersionRepoDep,
    program_repo: CourseVersionRepoDep,
    course_repo: CourseRepoDep,
    module_repo: ModuleRepoDep,
    lesson_repo: LessonRepoDep,
    member_repo: MemberRepoDep,
    identity: CurrentIdentity,
    session: DBSession,
):
    assignment = await assignment_repo.read(assignment_id)
    if assignment is None:
        raise NotFoundError("Assignment not found")
    program = await program_repo.read(assignment.course_version_id)
    if program is None:
        raise NotFoundError("Assignment program not found")
    await course_access(course_repo, member_repo, identity, UPDATE, program.course_id)
    return await create_revision(
        assignment_id,
        dto,
        assignment_repo,
        version_repo,
        program_repo,
        course_repo,
        module_repo,
        lesson_repo,
        session,
    )


@router.patch(
    "/{assignment_id}/type/{unit_type}/unit/{uid}/publish",
    dependencies=[Depends(check_access(UPDATE, get_unit_repo))],
    status_code=status.HTTP_200_OK,
    summary="Опубликовать задание",
)
async def publish_assignment(
    uid: UUID,
    unit_type: UnitType,
    assignment_id: UUID,
    repo: AssignmentRepoDep,
    course_repo: CourseRepoDep,
    program_repo: CourseVersionRepoDep,
    unit_repo: UnitRepoDep,
    session: DBSession,
) -> AssignmentResponse:
    assignment = await change_status(
        unit_id=uid,
        unit_type=unit_type,
        assignment_id=assignment_id,
        status=AssignmentStatus.PUBLISHED,
        repo=repo,
        course_repo=course_repo,
        program_repo=program_repo,
        unit_repo=unit_repo,
        session=session,
    )
    return AssignmentResponse.model_validate(assignment)


@router.delete(
    "/{assignment_id}/type/{unit_type}/unit/{uid}/archive",
    dependencies=[Depends(check_access(UPDATE, get_unit_repo))],
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Архивировать задание",
)
async def archive_assignment(
    uid: UUID,
    unit_type: UnitType,
    assignment_id: UUID,
    repo: AssignmentRepoDep,
    course_repo: CourseRepoDep,
    program_repo: CourseVersionRepoDep,
    unit_repo: UnitRepoDep,
    session: DBSession,
) -> None:
    await change_status(
        unit_id=uid,
        unit_type=unit_type,
        assignment_id=assignment_id,
        status=AssignmentStatus.ARCHIVED,
        repo=repo,
        course_repo=course_repo,
        program_repo=program_repo,
        unit_repo=unit_repo,
        session=session,
    )
