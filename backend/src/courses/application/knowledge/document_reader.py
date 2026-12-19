import re
from collections import defaultdict
from hashlib import blake2s
from itertools import groupby
from uuid import UUID

from src.core.others import tokens_encoder
from src.courses.application.knowledge.dtos import DocumentOutlineNode
from src.courses.application.knowledge.repos.document import DocumentRepository, SearchScope
from src.courses.domain.knowledge.enums import DocumentNodeType


class DocumentReader:
    CATALOG = 1500
    OUTLINE = 2000
    CONTENT = 6000
    RESERVED = 64
    INVALID = (
        "Некорректный курсор. "
        "Для первого запроса используй значение start. "
        "Для продолжения скопируй next_cursor из предыдущего ответа."
    )

    EMPTY = "Нет доступных данных для этого запроса."

    def __init__(self, repo: DocumentRepository, owner_id: UUID) -> None:
        self.repo = repo
        self.owner_id = owner_id

    @staticmethod
    def count(text: str) -> int:
        return len(tokens_encoder.encode(text, disallowed_special=()))

    def _scope(self, operation: str, ids: list[UUID], mode: int) -> str:
        key = f"{self.owner_id}:{operation}:{mode}:{sorted(set(ids))}"
        return blake2s(key.encode(), digest_size=8).hexdigest()

    @staticmethod
    def _start(cursor: str | None, scope: str) -> tuple[int, int] | None:
        if cursor is None:
            return 0, 0

        parts = cursor.split(":")
        if len(parts) != 3 or parts[0] != scope:
            return None
        if not all(s.isdecimal() and len(s) <= 9 for s in parts[1:]):
            return None
        return int(parts[1]), int(parts[2])

    @staticmethod
    def _more(text: str, scope: str, offset: int, char: int = 0) -> str:
        return f"{text}\nnext_cursor={scope}:{offset}:{char}"

    @staticmethod
    def _label(value: str | None, size: int = 160) -> str:
        return " ".join((value or "Без названия")[:size].split())

    def _clip(self, text: str, budget: int) -> str:
        if self.count(text) <= budget:
            return text
        lo, hi = 0, len(text)
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if self.count(text[:mid]) <= budget:
                lo = mid
            else:
                hi = mid
        return text[:lo]

    async def list_documents(self, cursor: str | None) -> str:
        scope = self._scope("catalog", [], 0)
        start = self._start(cursor, scope)
        if start is None or start[1]:
            return self.INVALID
        offset = start[0]
        docs = await self.repo.get_catalog(self.owner_id, limit=251, offset=offset)
        if not docs:
            return self.EMPTY
        budget = self.CATALOG - self.RESERVED
        lines, extras = [], []
        used = 0
        for doc in docs:
            tags = [doc.purpose] if doc.purpose != "general" else []
            if doc.is_required:
                tags.append("обязательный")
            if doc.warning:
                tags.append("⚠")
            title = self._clip(self._label(doc.title), 95)
            line = f"id={doc.ref} | title={title} · {doc.subtree_token_count}"
            if tags:
                line += " " + ", ".join(tags)
            used += self.count(line + "\n")
            if used > budget:
                break
            lines.append(line)
            extras.append(" · ".join(filter(None, (doc.warning, doc.summary))))
        if len(lines) < len(docs):
            return self._more("\n".join(lines), scope, offset + len(lines))
        share = (budget - used) // len(lines)
        if share >= 10:
            for i, extra in enumerate(extras):
                if extra:
                    lines[i] += " · " + self._clip(self._label(extra, 400), share - 3)
        tokens = sum(doc.subtree_token_count for doc in docs)
        lines.append(f"Конец каталога. На странице: {len(lines)} документов, {tokens} токенов.")
        return "\n".join(lines)

    async def get_outline(self, refs: list[str], depth: int | None, cursor: str | None) -> str:
        roots = await self.repo.resolve(self.owner_id, refs, False)
        if not roots:
            return self.EMPTY
        ids = [node.id for node in roots]
        depth = depth or 1
        scope = self._scope("outline", ids, depth)
        start = self._start(cursor, scope)
        if start is None or start[1]:
            return self.INVALID
        offset = start[0]
        rows = await self.repo.get_outline(self.owner_id, ids, depth, limit=301, offset=offset)
        children: dict[tuple[UUID, UUID | None], list[DocumentOutlineNode]] = defaultdict(list)
        lines: dict[tuple[UUID, UUID], str] = {}
        top = []
        remaining = self.OUTLINE - self.RESERVED
        for level, group in groupby(rows, key=lambda row: row.depth):
            batch = []
            for row in group:
                parent = row.root_id, row.parent_node_id
                flags = ("+" if row.has_children else "") + ("*" if row.has_content else "")
                prefix = "  " * level
                if level and parent not in lines:
                    prefix = f"parent={row.parent_ref} → "
                title = self._label(row.title if level else row.path)
                title = self._clip(title, 95)
                line = f"{prefix}id={row.ref} | title={title} · {row.subtree_token_count}{flags}"
                batch.append((row, line, self.count(line + "\n")))
            # Keep a complete level together unless that level alone exceeds a page.
            if lines and sum(cost for _, _, cost in batch) > remaining:
                break
            for row, line, cost in batch:
                if cost > remaining:
                    break
                remaining -= cost
                parent = row.root_id, row.parent_node_id
                if parent in lines:
                    children[parent].append(row)
                else:
                    top.append(row)
                lines[row.root_id, row.id] = line
            else:
                continue
            break
        ordered = []
        stack = top[::-1]
        while stack:
            node = stack.pop()
            key = node.root_id, node.id
            ordered.append(lines[key])
            stack.extend(reversed(children[key]))
        text = "\n".join(ordered)
        if len(ordered) < len(rows):
            return self._more(text, scope, offset + len(ordered))
        return text or self.EMPTY

    async def read_blocks(self, refs: list[str], cursor: str | None) -> str:
        nodes = await self.repo.resolve(self.owner_id, refs, False, include_text=True)
        blocks = {node.ref: node for node in nodes if node.node_type == DocumentNodeType.TEXT}
        refs = list(dict.fromkeys(refs))
        missing = [ref for ref in refs if ref not in blocks]
        if not blocks:
            return "Нет доступных блоков. Используй source_ref из search_documents."
        scope = self._scope("blocks:" + ",".join(refs), [n.id for n in blocks.values()], 0)
        start = self._start(cursor, scope)
        if start is None or start[0] >= len(refs):
            return self.INVALID
        offset, char = start
        parts = []
        if missing:
            parts.append("Недоступны или не являются блоками: " + ", ".join(missing))
        remaining = self.CONTENT - self.RESERVED - self.count("".join(parts))
        for index in range(offset, len(refs)):
            node = blocks.get(refs[index])
            if node is None:
                continue
            text = node.content or ""
            if char > len(text):
                return self.INVALID
            page = f" стр.{node.page}" if node.page else ""
            header = f"source_ref={node.ref}{page} | {self._clip(node.path, 80)}\n"
            available = remaining - self.count(header) - 2
            if available <= 0:
                return self._more("\n".join(parts), scope, index, char)
            piece = self._clip(text[char:], available)
            parts.append(header + piece)
            if char + len(piece) < len(text):
                return self._more("\n".join(parts), scope, index, char + len(piece))
            remaining -= self.count(parts[-1]) + 2
            char = 0
        return "\n".join(parts)

    @staticmethod
    def _excerpt(text: str, queries: list[str]) -> str:
        value = text.lower()
        exact = [value.find(query.lower()) for query in queries]
        index = min((pos for pos in exact if pos >= 0), default=-1)
        if index < 0:
            stems = set(re.findall(r"\b\w{3,5}", " ".join(queries).lower()))
            positions = [m.start() for m in re.finditer(r"\b\w{3,5}", value) if m[0] in stems]
            index = max(
                positions,
                key=lambda pos: sum(stem in value[pos : pos + 240] for stem in stems),
                default=0,
            )
        start = max(0, min(index - 90, len(text) - 370))
        return text[start : start + 370]

    async def search_documents(
        self,
        queries: list[str],
        refs: list[str] | None,
        cursor: str | None,
        scope: SearchScope = "all",
    ) -> str:
        queries = [query.strip() for query in queries]
        if not queries or not all(queries):
            return "Укажи непустые поисковые запросы."
        ids = None
        if refs is not None:
            ids = [n.id for n in await self.repo.resolve(self.owner_id, refs, True)]
            if not ids:
                return self.EMPTY
        cursor_scope = self._scope(f"search:{scope}:{queries!r}", ids or [], 0)
        start = self._start(cursor, cursor_scope)
        if start is None or start[1]:
            return self.INVALID
        offset = start[0]
        size = max(3, len(queries) * 2)
        matches = await self.repo.search_documents(
            self.owner_id, queries, ids, limit=size + 1, offset=offset, scope=scope
        )
        lines = []
        for hit in matches[:size]:
            page = f" стр.{hit.page}" if hit.page else ""
            topics = sorted(hit.topics)
            excerpt = self._excerpt(hit.excerpt, [queries[i - 1] for i in topics])
            line = (
                f"темы={topics} source_ref={hit.source_ref}{page} | "
                f"{self._clip(hit.path, 80)}\n{excerpt}"
            )
            line = self._clip(line, self.CATALOG - self.RESERVED)
            if self.count("\n".join([*lines, line])) > self.CATALOG - self.RESERVED:
                break
            lines.append(line)
        if len(lines) < len(matches):
            return self._more("\n".join(lines), cursor_scope, offset + len(lines))
        return "\n".join(lines) or "Совпадений не найдено."
