from typing import Protocol

from uuid import UUID

from src.courses.application.catalog.dtos import BasicInfoDTO, ModuleBasicInfoDTO
from src.courses.application.catalog.dtos.basic import LearningModuleDTO
from src.courses.application.catalog.dtos.module import CopyModuleDTO
from src.courses.application.catalog.repos import BasicCourseRepository
from src.courses.domain.catalog.entities import Module


class ModuleRepository(BasicCourseRepository[Module, ModuleBasicInfoDTO], Protocol):
    async def select_learning_structure_by_version(
        self, version_id: UUID
    ) -> list[LearningModuleDTO]: ...

    async def select_lessons_by_id_module(self, module_id: UUID) -> list[BasicInfoDTO]:
        """Выбирает краткие данные уроков, входящих в указанный модуль."""
        ...

    async def lock_courses(
        self,
        course_ids: set[UUID],
    ) -> None: ...

    async def has_delete_dependencies(self, module_id: UUID) -> bool: ...

    async def read_active_for_update(self, module_id: UUID) -> Module | None: ...

    async def lock_module(self, module_id: UUID) -> None: ...

    async def copy_to_draft(
        self,
        source_module_id: UUID,
        target_version_id: UUID,
        *,
        dto: CopyModuleDTO,
        copy_content: bool,
        copy_assignments: bool,
    ) -> Module: ...

    async def find_rank_bounds(
        self,
        course_version_id: UUID,
        *,
        before_id: UUID | None = None,
        after_id: UUID | None = None,
        exclude_id: UUID | None = None,
    ) -> tuple[str | None, str | None]: ...
