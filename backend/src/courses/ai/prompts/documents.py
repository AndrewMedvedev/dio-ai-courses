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
            "При первом вызове и любом изменении параметров используй start. "
            "Для следующей страницы скопируй next_cursor, сохранив параметры и их порядок."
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
    source_refs: list[BlockRef] = Field(
        min_length=1,
        max_length=15,
        description=(
            "Скопируй source_ref из search_documents, включая блоки «До» и «После». "
            "Не передавай document_id и section_id. Не вычисляй ссылки самостоятельно."
        ),
    )


class DocumentSearchInput(CatalogInput):
    scope: SearchScope = Field(
        default="all", description="all — всё, titles — заголовки, content — текстовые блоки"
    )
    queries: list[Annotated[str, Field(max_length=160)]] = Field(
        min_length=1,
        max_length=5,
        description="Независимые темы: по одному термину или короткой фразе на элемент.",
    )

    node_ids: list[NodeRef] = Field(
        default_factory=list,
        max_length=10,
        description="document_id или section_id для поиска. [] — вся библиотека.",
    )
