from typing import Protocol

from collections.abc import Sequence
from uuid import UUID

from src.courses.application.catalog.dtos import BasicInfoDTO, ModuleBasicInfoDTO
from src.courses.application.catalog.dtos.module import CopyModuleDTO
from src.courses.application.catalog.positioning import RankedEntity
from src.courses.application.catalog.repos import BasicCourseRepository
from src.courses.domain.catalog.entities import Module


class ModuleRepository(BasicCourseRepository[Module, ModuleBasicInfoDTO], Protocol):
    async def select_lessons_by_id_module(self, module_id: UUID) -> list[BasicInfoDTO]:
        """Выбирает краткие данные уроков, входящих в указанный модуль."""
        ...

    async def has_delete_dependencies(self, module_id: UUID) -> bool: ...

    async def move(
        self, module: Module, target_version_id: UUID, rank: str
    ) -> Module | None: ...

    async def copy_to_draft(
        self,
        source_module_id: UUID,
        target_version_id: UUID,
        *,
        dto: CopyModuleDTO,
        copy_content: bool,
        copy_assignments: bool,
    ) -> Module: ...

    async def list_positions(self, course_version_id: UUID) -> Sequence[RankedEntity]: ...
