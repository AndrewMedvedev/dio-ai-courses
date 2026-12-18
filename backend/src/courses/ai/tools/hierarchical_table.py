from typing import Any

from uuid import UUID

from ddf.application.dtos import OffsetPagination
from pydantic import BaseModel, PositiveInt
from pydantic.fields import Field

from src.core.database import session_factory
from src.courses.ai.schemas.contexts import Context, RuntimeContext
from src.courses.infra.knowledge.database.repos.document import (
    SqlDocumentRepository,
)
from src.llm_service import Runtime, tool


class PageParams(BaseModel):
    page: PositiveInt = Field(
        default=1,
        description="Номер страницы, начинается с 1",
    )


@tool(
    name="get_table_of_contents",
    description=(
        "Возвращает страницу документов текущего пользователя. "
        "Для просмотра корневых разделов документа передай полученный "
        "toc_id как parent_id в get_titles. Если has_next=true, "
        "повтори вызов со следующим номером page. Если документ содержит "
        "текст до первого заголовка, передай toc_id в get_content."
    ),
)
async def get_table_of_contents(
    runtime: Runtime[Context, RuntimeContext],
    page_params: PageParams,
) -> dict[str, Any]:
    async with session_factory() as session:
        documents = await SqlDocumentRepository(session=session).find_tocs(
            owner_id=runtime.context.user_id,
            pagination=OffsetPagination(page=page_params.page),
        )

    items = [
        {
            "toc_id": str(document.id),
            "toc": document.title,
        }
        for document in documents.items
    ]

    return {
        **documents.meta.model_dump(exclude={"type"}),
        "items": items,
        "message": (
            None if items else "У текущего пользователя нет документов на указанной странице"
        ),
    }


@tool(
    name="get_titles",
    description=(
        "Возвращает страницу непосредственных дочерних разделов документа "
        "или другого раздела текущего пользователя. Передай toc_id "
        "документа или heading_id раздела как parent_id. Для обхода "
        "следующего уровня повтори get_titles с полученным heading_id. "
        "Если has_next=true, повтори вызов со следующим номером page. "
        "Для получения текста выбранного узла используй get_content."
    ),
)
async def get_titles(
    runtime: Runtime[Context, RuntimeContext],
    parent_id: UUID,
    page_params: PageParams,
) -> dict[str, Any]:
    async with session_factory() as session:
        headings = await SqlDocumentRepository(session=session).find_headings(
            owner_id=runtime.context.user_id,
            parent_id=parent_id,
            pagination=OffsetPagination(page=page_params.page),
        )

        items = [
            {
                "heading_id": str(heading.id),
                "title": heading.title,
            }
            for heading in headings.items
        ]

        return {
            **headings.meta.model_dump(exclude={"type"}),
            "items": items,
            "message": (
                None
                if items
                else (
                    "Узел не найден, недоступен текущему пользователю, "
                    "не содержит дочерних разделов или указанная страница пуста"
                )
            ),
        }


@tool(
    name="get_content",
    description=(
        "Возвращает страницу непосредственного текста документа "
        "или раздела текущего пользователя. Не включает текст вложенных "
        "разделов. Передай toc_id документа или heading_id раздела как "
        "parent_id. Если has_next=true, повтори вызов со следующим "
        "номером page. Для вложенных разделов используй get_titles."
    ),
)
async def get_content(
    runtime: Runtime[Context, RuntimeContext],
    parent_id: UUID,
    page_params: PageParams,
) -> dict[str, Any]:
    async with session_factory() as session:
        chunks = await SqlDocumentRepository(session=session).find_text_chunks(
            owner_id=runtime.context.user_id,
            parent_id=parent_id,
            pagination=OffsetPagination(page=page_params.page),
        )

        contents = [
            chunk.content.strip()
            for chunk in chunks.items
            if chunk.content and chunk.content.strip()
        ]

        return {
            "parent_id": str(parent_id),
            **chunks.meta.model_dump(exclude={"type"}),
            "content": "\n\n".join(contents) if contents else None,
            "message": (
                None
                if contents
                else (
                    "Узел не найден, недоступен текущему пользователю, "
                    "не содержит непосредственного текста или указанная страница пуста"
                )
            ),
        }
