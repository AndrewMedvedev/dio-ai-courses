# pyright: reportArgumentType=false, reportAttributeAccessIssue=false

from ddf.infra.database.sqlalchemy.data_mapper import DataMapper

from src.courses.domain.generation.entities import GenerationSession
from src.courses.domain.generation.enums import GenerationStatus

from .models import GenerationSessionOrm


class GenerationSessionMapper(DataMapper[GenerationSession, GenerationSessionOrm]):
    @staticmethod
    def from_model(model: GenerationSessionOrm) -> GenerationSession:
        return GenerationSession(
            id=model.id,
            created_at=model.created_at,
            updated_at=model.updated_at,
            creator_id=model.creator_id,
            status=GenerationStatus(model.status),
            generation_key=model.generation_key,
        )

    @staticmethod
    def to_model(entity: GenerationSession) -> GenerationSessionOrm:
        return GenerationSessionOrm(
            id=entity.id,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            creator_id=entity.creator_id,
            status=entity.status.value,
            generation_key=entity.generation_key,
        )
