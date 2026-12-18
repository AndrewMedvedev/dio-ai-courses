from typing import Any, Protocol

from uuid import UUID

from ddf.application.utils import Repository
from ddf.domain.models import Entity


class CourseOwnershipRepository(Protocol):
    async def read_course_ownership(
        self,
        uid: UUID,
    ) -> tuple[UUID, UUID, UUID | None] | None: ...

    async def read_course_organization_id(
        self,
        uid: UUID,
    ) -> UUID | None: ...


class BasicCourseRepository[EntityT: Entity, BasicInfoT](
    Repository[EntityT],
    CourseOwnershipRepository,
    Protocol,
):
    async def get_by_id_basic_info(self, uid: UUID) -> BasicInfoT | None:
        """Возвращает краткую информацию о сущности без загрузки всех данных."""

    async def read_assignment_context(self, uid: UUID) -> dict[str, Any] | None:
        """Возвращает учебный материал юнита для генерации задания."""
        ...
