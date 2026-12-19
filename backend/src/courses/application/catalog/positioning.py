from typing import NamedTuple

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from ddf.application.exceptions import NotFoundError

from src.courses.domain.catalog.ranking import rank_between

from .dtos.position import RelativePosition


class RankedEntity(NamedTuple):
    id: UUID
    rank: str
    deleted_at: datetime | None = None


def resolve_rank(
    siblings: Sequence[RankedEntity],
    position: RelativePosition,
    *,
    exclude_id: UUID | None = None,
) -> str:
    anchor_id = position.before_id or position.after_id

    if exclude_id is not None:
        if anchor_id == exclude_id:
            raise ValueError("An item cannot be positioned relative to itself.")
        siblings = [item for item in siblings if item.id != exclude_id]

    if anchor_id is None:
        last_rank = siblings[-1].rank if siblings else None
        return rank_between(last_rank, None)

    index = next(
        (
            index
            for index, sibling in enumerate(siblings)
            if sibling.id == anchor_id and sibling.deleted_at is None
        ),
        None,
    )

    if index is None:
        raise NotFoundError(f"Position anchor {anchor_id} was not found")

    if position.before_id is not None:
        before = siblings[index - 1].rank if index > 0 else None
        return rank_between(before, siblings[index].rank)

    after = siblings[index + 1].rank if index + 1 < len(siblings) else None
    return rank_between(siblings[index].rank, after)
