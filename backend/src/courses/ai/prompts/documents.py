from typing import Annotated

from pydantic import BaseModel, Field

from src.courses.application.knowledge.repos.document import SearchScope

BlockRef = Annotated[str, Field(min_length=14, max_length=23)]
NodeRef = Annotated[str, Field(min_length=12, max_length=23)]


class CatalogInput(BaseModel):
    cursor: str = Field(
        default="start",
        max_length=48,
        min_length=5,
        description=(
            "start — новый запрос. Для продолжения скопируй next_cursor, не меняя "
            "остальные параметры и порядок элементов. Нет next_cursor — конец выдачи."
        ),
    )

    @property
    def continuation(self) -> str | None:
        return None if self.cursor == "start" else self.cursor


class OutlineInput(CatalogInput):
    node_ids: list[NodeRef] = Field(
        min_length=1,
        max_length=10,
        description="document_id или section_id из каталога или оглавления.",
    )

    depth: int = Field(
        default=1,
        ge=1,
        le=6,
        description="Число уровней подразделов, обычно 1.",
    )


class ReadBlocksInput(CatalogInput):
    node_ids: list[BlockRef] = Field(
        min_length=1,
        max_length=15,
        description="Только source_ref из поиска, включая блоки «До» и «После».",
    )


class DocumentSearchInput(CatalogInput):
    scope: SearchScope = Field(
        default="all", description="all — всё, titles — заголовки, content — текстовые блоки"
    )
    queries: list[Annotated[str, Field(max_length=160, pattern=r"\S")]] = Field(
        min_length=1,
        max_length=5,
        description="Независимые темы: по одному термину или короткой фразе на элемент.",
    )

    node_ids: list[NodeRef] = Field(
        default_factory=list,
        max_length=10,
        description="document_id или section_id для поиска. [] — вся библиотека.",
    )
