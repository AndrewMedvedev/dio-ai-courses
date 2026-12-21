import hashlib
from datetime import UTC, datetime
from uuid import UUID

from src.courses.application.knowledge.repos import VectorRepository


async def index_web_research(
    repo: VectorRepository,
    *,
    course_version_id: UUID,
    claim: str,
    evidence: str,
    source_title: str,
    source_organization: str | None,
    source_url: str,
    date_publication: datetime | None,
    quality_score: float | None,
) -> None:
    normalized_claim = " ".join(claim.split())
    document_id = hashlib.sha256(
        f"{course_version_id}|web_research|{source_url.strip()}|{normalized_claim}".encode()
    ).hexdigest()
    publication = date_publication.isoformat() if date_publication else None
    indexed_text = "\n".join(
        [
            f"Утверждение: {claim}",
            f"Подтверждение: {evidence}",
            f"Источник: {source_title}",
            f"Организация: {source_organization or 'не указана'}",
            f"URL: {source_url}",
            f"Дата публикации/обновления: {publication or 'не установлена'}",
        ]
    )
    await repo.create(
        text=indexed_text,
        document_id=document_id,
        metadata={
            "course_version_id": str(course_version_id),
            "category": "web_research",
            "quote_verified": True,
            "document_id": document_id,
            "claim": claim,
            "evidence": evidence,
            "source_title": source_title,
            "source_organization": source_organization,
            "source_url": source_url,
            "date_publication": publication,
            "date_indexed": datetime.now(UTC).isoformat(),
            "quality_score": quality_score,
        },
    )
