from uuid import UUID

from ddf.ratelimit import TokenBucketPolicy
from ddf.ratelimit.fastapi import rate_limit
from fastapi import APIRouter, Depends, status

from src.courses.ai.external_agents.assignmenter import evaluate, generate
from src.courses.api.dependencies.access import check_access
from src.courses.api.dependencies.repos import UnitRepoDep, get_assignment_repo, get_unit_repo
from src.courses.api.dependencies.services import get_identity_id
from src.courses.application.assessment.dtos.evaluation import (
    CreateEvaluationDTO,
    EvaluateAssignmentRequest,
)
from src.courses.application.assessment.dtos.version import (
    CreateAssignmentContent,
)
from src.courses.domain.assessment.enums import AssignmentType, UnitType
from src.courses.domain.permissions.assessment import REVIEW
from src.courses.domain.permissions.courses import UPDATE

router = APIRouter(prefix="/assignments", tags=["AI assignments"])


@router.post(
    "/generate/{unit_type}/{uid}",
    summary="Сгенерировать задание с помощью AI",
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(
            rate_limit(
                "assignments:ai:generate",
                TokenBucketPolicy(capacity=5, refill_rate=1),
                identity=get_identity_id,
            )
        ),
        Depends(check_access(UPDATE, get_unit_repo)),
    ],
)
async def generate_assignment(
    uid: UUID,
    unit_type: UnitType,  # noqa: ARG001
    assignment_type: AssignmentType,
    unit_repo: UnitRepoDep,
) -> CreateAssignmentContent:
    return await generate(unit_repo, uid, assignment_type)


@router.post(
    "/{uid}/evaluate",
    summary="Проверить ответ на задание с помощью AI",
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(
            rate_limit(
                "assignments:ai:evaluate",
                TokenBucketPolicy(capacity=5, refill_rate=1),
                identity=get_identity_id,
            )
        ),
        Depends(check_access(REVIEW, get_assignment_repo)),
    ],
)
async def evaluate_assignment(
    uid: UUID,  # noqa: ARG001
    request: EvaluateAssignmentRequest,
) -> CreateEvaluationDTO:
    return await evaluate(request.content, request.answers, request.rules)
