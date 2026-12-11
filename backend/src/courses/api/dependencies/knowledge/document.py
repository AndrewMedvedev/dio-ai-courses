from uuid import UUID

from langchain_core.documents import Document
from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.application.knowledge.repos import (
    DocumentRepository,
)
from src.courses.domain.knowledge.entities import (
    Document as EntityDocument,
)
from src.courses.domain.knowledge.enums import DocumentNodeType
from src.courses.infra.knowledge.documents import (
    get_header_order,
    get_heading_chain,
    get_heading_keys,
)


def _take_next_position(
    positions: dict[UUID, int],
    parent_id: UUID,
) -> int:
    """Возвращает следующую позицию среди детей одного родителя."""
    position = positions.get(parent_id, 0)
    positions[parent_id] = position + 1
    return position


async def create_document(
    repo: DocumentRepository,
    session: AsyncSession,
    docs: list[Document],
    file_name: str,
    user_id: UUID,
) -> None:
    """
    Сохраняет chunks как иерархическое дерево документа.

    Для файла создаётся один TOC-корень. Заголовки сохраняются как
    HEADING, а текстовые chunks — как TEXT.
    """
    node_cache: dict[tuple[str, ...], EntityDocument] = {}
    child_positions: dict[UUID, int] = {}
    header_order = get_header_order()

    try:
        root = await repo.create(
            EntityDocument(
                owner_id=user_id,
                node_type=DocumentNodeType.TOC,
                position=0,
                title=file_name,
            )
        )

        for document in docs:
            content = document.page_content.strip()

            if not content:
                continue

            heading_chain = get_heading_chain(
                document,
                header_order,
            )
            heading_keys = get_heading_keys(document, heading_chain)

            parent = root
            current_path: tuple[str, ...] = ()

            for title, heading_key in zip(
                heading_chain,
                heading_keys,
                strict=True,
            ):
                current_path = (*current_path, heading_key)
                heading = node_cache.get(current_path)

                if heading is None:
                    heading = await repo.create(
                        EntityDocument(
                            owner_id=user_id,
                            node_type=DocumentNodeType.HEADING,
                            parent_node_id=parent.id,
                            position=_take_next_position(
                                child_positions,
                                parent.id,
                            ),
                            title=title,
                        )
                    )
                    node_cache[current_path] = heading

                parent = heading

            await repo.create(
                EntityDocument(
                    owner_id=user_id,
                    node_type=DocumentNodeType.TEXT,
                    parent_node_id=parent.id,
                    position=_take_next_position(
                        child_positions,
                        parent.id,
                    ),
                    content=content,
                )
            )

        await session.commit()

    except BaseException:
        await session.rollback()
        raise
