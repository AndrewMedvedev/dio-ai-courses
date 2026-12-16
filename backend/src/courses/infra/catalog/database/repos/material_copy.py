from copy import deepcopy
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.domain.assessment.enums import AssignmentStatus
from src.courses.infra.assessment.database.models import AssignmentOrm, AssignmentVersionOrm


async def copy_unit_assignments(
    session: AsyncSession,
    source_version_id: UUID,
    target_version_id: UUID,
    unit_mapping: dict[tuple[str, UUID], UUID],
    *,
    source_is_draft: bool,
) -> list[object]:
    if not unit_mapping:
        return []
    permitted_statuses = (
        (AssignmentStatus.DRAFT.value, AssignmentStatus.PUBLISHED.value)
        if source_is_draft
        else (AssignmentStatus.PUBLISHED.value,)
    )
    source_unit_ids = {source_id for _, source_id in unit_mapping}
    source_unit_types = {unit_type for unit_type, _ in unit_mapping}
    assignments = list(
        (
            await session.scalars(
                select(AssignmentOrm)
                .where(
                    AssignmentOrm.course_version_id == source_version_id,
                    AssignmentOrm.unit_type.in_(source_unit_types),
                    AssignmentOrm.unit_id.in_(source_unit_ids),
                    AssignmentOrm.status.in_(permitted_statuses),
                    AssignmentOrm.deleted_at.is_(None),
                )
                .order_by(AssignmentOrm.id)
            )
        ).all()
    )
    assignments = [item for item in assignments if (item.unit_type, item.unit_id) in unit_mapping]
    if not assignments:
        return []

    revisions = list(
        (
            await session.scalars(
                select(AssignmentVersionOrm)
                .where(
                    AssignmentVersionOrm.assignment_id.in_([item.id for item in assignments]),
                    AssignmentVersionOrm.deleted_at.is_(None),
                )
                .order_by(
                    AssignmentVersionOrm.assignment_id,
                    AssignmentVersionOrm.version.desc(),
                )
            )
        ).all()
    )
    latest: dict[UUID, AssignmentVersionOrm] = {}
    for revision in revisions:
        latest.setdefault(revision.assignment_id, revision)

    copied: list[object] = []
    for source in assignments:
        revision = latest.get(source.id)
        if revision is None:
            raise ValueError(f"Assignment {source.id} has no active revision")
        assignment_id = uuid4()
        copied.extend(
            [
                AssignmentOrm(
                    id=assignment_id,
                    course_version_id=target_version_id,
                    type=source.type,
                    source=source.source,
                    status=source.status,
                    unit_type=source.unit_type,
                    unit_id=unit_mapping[(source.unit_type, source.unit_id)],
                ),
                AssignmentVersionOrm(
                    id=uuid4(),
                    assignment_id=assignment_id,
                    version=1,
                    title=revision.title,
                    description=revision.description,
                    content=deepcopy(revision.content),
                    rules=deepcopy(revision.rules),
                ),
            ]
        )
    return copied
