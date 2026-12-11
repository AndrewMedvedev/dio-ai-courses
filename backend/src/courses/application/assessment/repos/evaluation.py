from typing import Protocol

from uuid import UUID

from ddf.application.dtos import OffsetPagination, Page
from ddf.application.repositories import Repository

from src.courses.domain.assessment.entities import AssignmentEvaluation
from src.courses.domain.assessment.enums import ExaminerType


class EvaluationRepository(Repository[AssignmentEvaluation], Protocol):
    async def find_completed(
        self,
        attempt_id: UUID,
        examiner_type: ExaminerType,
    ) -> list[AssignmentEvaluation]: ...

    async def read_attempt_evaluations(
        self,
        attempt_id: UUID,
        pagination: OffsetPagination,
    ) -> Page[AssignmentEvaluation]: ...

    async def exist_with_examiner_and_attempt(
        self,
        examiner_id: UUID,
        attempt_id: UUID,
    ) -> bool: ...
