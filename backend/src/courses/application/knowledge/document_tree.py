from collections.abc import Callable, Iterable
from secrets import token_hex
from uuid import UUID, uuid7

from sqlalchemy.ext.asyncio import AsyncSession

from src.courses.application.knowledge.repos.document import DocumentRepository
from src.courses.domain.knowledge.entities import Document
from src.courses.domain.knowledge.enums import DocumentNodeType


def _take_next_position(
    positions: dict[UUID, int],
    parent_id: UUID,
) -> int:
    """Возвращает следующую позицию среди детей одного родителя."""
    position = positions.get(parent_id, 0)
    positions[parent_id] = position + 1
    return position


def _sample(values: list[str], limit: int = 8) -> str:
    if len(values) > limit:
        values = [values[i * (len(values) - 1) // (limit - 1)] for i in range(limit)]
    return "; ".join(dict.fromkeys(" ".join(v.split())[:40] for v in values))


def build_tree(
    chunks: Iterable[tuple[list[str], list[str], str, int | None]], file_name: str,
    user_id: UUID, count: Callable[[str], int],
) -> list[Document]:
    document_id = uuid7()
    key = token_hex(6)
    root = Document(
        ref=key, path=file_name,
        id=document_id, document_id=document_id, owner_id=user_id,
        node_type=DocumentNodeType.TOC, title=file_name,
    )
    nodes = [root]
    positions: dict[UUID, int] = {}
    previous_keys: list[str] = []
    branch = [root]
    topics: dict[UUID, list[str]] = {}
    previous: Document | None = None

    for titles, keys, content, page in chunks:
        if not content:
            continue
        common = 0
        for old, new in zip(previous_keys, keys, strict=False):
            if old != new:
                break
            common += 1
        del branch[common + 1:]
        previous_keys = keys
        for title in titles[common:]:
            parent = branch[-1]
            heading = Document(
                ref=f"{key}:{len(nodes)}", path=f"{parent.path} → {title}", page=page,
                document_id=document_id, owner_id=user_id, parent_node_id=parent.id,
                node_type=DocumentNodeType.HEADING, title=title, depth=len(branch),
                preorder=len(nodes), position=_take_next_position(positions, parent.id),
            )
            branch.append(heading)
            nodes.append(heading)
            topics.setdefault(parent.id, []).append(title)

        size = count(content)
        for ancestor in branch:
            ancestor.subtree_end = len(nodes)
            ancestor.subtree_token_count += size
        parent = branch[-1]
        prefix = ""
        if previous is not None and previous.parent_node_id == parent.id:
            prefix = (previous.content or "")[-200:]
        previous = Document(
            ref=f"{key}:{len(nodes)}", page=page, search_prefix=prefix, path=parent.path,
            document_id=document_id, owner_id=user_id, parent_node_id=parent.id,
            node_type=DocumentNodeType.TEXT, content=content, depth=len(branch),
            preorder=len(nodes), subtree_end=len(nodes), token_count=size,
            subtree_token_count=size, position=_take_next_position(positions, parent.id),
        )
        nodes.append(previous)
        if not parent.summary:
            parent.summary = " ".join(content[:220].split())

    for node in nodes:
        if node.id in topics:
            node.summary = _sample(topics[node.id])
    if root.id not in topics:
        root.summary = _sample([n.content[:80] for n in nodes if n.content], 4)
    if any(n.title and n.title.endswith("(авто)") for n in nodes):
        root.warning = "Структура построена автоматически"
        root.summary = _sample([n.content[:80] for n in nodes if n.content], 5)
    if any(n.node_type == DocumentNodeType.HEADING and n.subtree_token_count > 25000
           and n.id not in topics for n in nodes):
        root.warning = "Есть крупные разделы без подзаголовков"
    return nodes


async def save_tree(repo: DocumentRepository, session: AsyncSession, nodes: list[Document]) -> None:
    try:
        await repo.create_tree(nodes)
        await session.commit()
    except BaseException:
        await session.rollback()
        raise
