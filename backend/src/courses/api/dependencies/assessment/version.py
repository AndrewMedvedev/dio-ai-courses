from typing import Annotated

from uuid import UUID

from ddf.application.utils import get_or_raise_not_found
from fastapi import Depends

from src.courses.api.dependencies.repos import VersionRepoDep
from src.courses.application.assessment.dtos.version import VersionResponse
from src.courses.domain.assessment.entities import AssignmentVersion


async def read_version(version_id: UUID, repo: VersionRepoDep) -> VersionResponse:
    version = await get_or_raise_not_found(repo.read, version_id, AssignmentVersion)
    return VersionResponse.model_validate(version)


GetVersionDep = Annotated[VersionResponse, Depends(read_version)]
