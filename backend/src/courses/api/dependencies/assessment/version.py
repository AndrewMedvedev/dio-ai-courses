from typing import Annotated

from uuid import UUID

from ddf.application.utils import NotFoundError
from fastapi import Depends

from src.courses.api.dependencies.repos import VersionRepoDep
from src.courses.application.assessment.dtos.version import VersionResponse


async def read_version(
    uid: UUID,
    version_id: UUID,
    version_repo: VersionRepoDep,
) -> VersionResponse:
    version = await version_repo.read_for_course(version_id, uid)
    if version is None:
        raise NotFoundError("Assignment version not found in this course")
    return VersionResponse.model_validate(version)


GetVersionDep = Annotated[VersionResponse, Depends(read_version)]
