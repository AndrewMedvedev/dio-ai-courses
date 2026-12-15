from fastapi import APIRouter

from src.courses.api.dependencies.assessment.version import (
    GetStudentVersionDep,
    GetTeacherVersionDep,
)
from src.courses.application.assessment.dtos.version import MemberVersionResponse, VersionResponse

router = APIRouter(prefix="/assignments/{assignment_id}/versions", tags=["Assignment versions"])


@router.get(
    "/{version_id}/member", summary="Get the current assignment version for the enrolled student"
)
async def get_version_for_member(version: GetStudentVersionDep) -> MemberVersionResponse:
    return version


@router.get("/{version_id}", summary="Get an assignment version for course staff")
async def get_version_for_teacher(version: GetTeacherVersionDep) -> VersionResponse:
    return version
