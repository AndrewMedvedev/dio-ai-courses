from dataclasses import dataclass
from uuid import UUID

from ddf.domain.models import Entity

from src.courses.domain.generation.enums import GenerationStatus


@dataclass(kw_only=True, slots=True)
class GenerationSession(Entity):
    creator_id: UUID
    status: GenerationStatus = GenerationStatus.PENDING
    generation_key: str

    def change_status(self, status: GenerationStatus) -> None:
        if self.status == GenerationStatus.CANCELLING and status in {
            GenerationStatus.RUNNING,
            GenerationStatus.COMPLETED,
            GenerationStatus.INCOMPLETE,
        }:
            return
        if self.status not in {
            GenerationStatus.CANCELLED,
            GenerationStatus.COMPLETED,
            GenerationStatus.INCOMPLETE,
            GenerationStatus.FAILED,
        }:
            self.status = status
