from typing import Literal

from collections import defaultdict
from hashlib import blake2s
from itertools import groupby
from uuid import UUID

from src.core.others import tokens_encoder
from src.courses.application.knowledge.dtos import DocumentOutlineNode
from src.courses.application.knowledge.repos.document import DocumentRepository, SearchScope
from src.courses.domain.knowledge.entities import Document
from src.courses.domain.knowledge.enums import DocumentNodeType

ReadMode = Literal["preview", "balanced", "sequential"]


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
        depth = depth or 6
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

    async def read_sections(
        self,
        refs: list[str],
        recursive: bool,
        cursor: str | None,
        mode: ReadMode,
    ) -> str:
        roots = await self.repo.resolve(
            self.owner_id,
            refs,
            recursive and mode != "preview",
            include_text=True,
        )
        if not roots:
            return self.EMPTY
        if mode == "preview":
            if cursor:
                return self.INVALID
            share = self.OUTLINE // len(roots)
            return "\n".join(
                self._clip(
                    f"id={node.ref} | path={node.path} · {node.subtree_token_count} "
                    f"{node.warning or ''}\n{node.summary or node.content or ''}",
                    share - 2,
                )
                for node in roots
            )
        if mode == "sequential" or len(roots) == 1:
            return await self._read(roots, recursive, cursor, self.CONTENT)
        if cursor:
            return "Продолжай одну ветку: её ID и next_cursor."
        # Short branches release their unused share for the remaining sources.
        remaining = self.CONTENT
        if remaining // len(roots) < 150:
            return "Недостаточно бюджета для всех веток. Выбери меньше разделов."
        parts = []
        for i, node in enumerate(sorted(roots, key=lambda n: n.subtree_token_count)):
            share = remaining // (len(roots) - i)
            text = await self._read([node], recursive, None, share - 2)
            parts.append(text)
            remaining -= self.count(text) + 2
        return "\n\n".join(parts)

    async def _read(
        self,
        roots: list[Document],
        recursive: bool,
        cursor: str | None,
        budget: int,
    ) -> str:
        ids = [n.id for n in roots]
        scope = self._scope("read", ids, int(recursive))
        start = self._start(cursor, scope)
        if start is None:
            return self.INVALID
        offset, char = start
        remaining = budget - self.RESERVED
        parts = []
        while True:
            rows = await self.repo.get_subtree_content(
                self.owner_id,
                ids,
                recursive,
                limit=17,
                offset=offset,
            )
            for row in rows[:16]:
                page = f" стр.{row.page}" if row.page else ""
                if row.node_type == DocumentNodeType.TEXT:
                    block = row.content or ""
                    header = f"\nsource_ref={row.ref}{page} | "
                    if not parts:
                        header += self._clip(row.path, min(100, remaining // 3)) + "\n"
                else:
                    block = row.path if not row.depth or not parts else row.title or ""
                    header = f"\n\n{'#' * min(row.depth + 1, 6)} id={row.ref}{page} | "
                if char > len(block):
                    return self.INVALID
                rest = block[char:]
                available = remaining - self.count(header) - 2
                if available < 8:
                    return self._more("".join(parts), scope, offset, char)
                piece = self._clip(rest, available)
                if len(piece) < len(rest) and parts and self.count(rest) < budget // 2:
                    return self._more("".join(parts), scope, offset, char)
                parts.append(header + piece)
                remaining -= self.count(parts[-1]) + 1
                if len(piece) < len(rest):
                    return self._more("".join(parts), scope, offset, char + len(piece))
                offset += 1
                char = 0
            if len(rows) <= 16:
                return "".join(parts) or self.EMPTY

    async def search_documents(
        self,
        query: str,
        refs: list[str] | None,
        cursor: str | None,
        scope: SearchScope = "all",
    ) -> str:
        query = query.strip()
        if not query:
            return "Укажи непустой поисковый запрос."
        ids = None
        if refs is not None:
            ids = [n.id for n in await self.repo.resolve(self.owner_id, refs, True)]
            if not ids:
                return self.EMPTY
        cursor_scope = self._scope(f"search:{scope}:{query}", ids or [], 0)
        start = self._start(cursor, cursor_scope)
        if start is None or start[1]:
            return self.INVALID
        offset = start[0]
        matches = await self.repo.search_documents(
            self.owner_id, query, ids, limit=9, offset=offset, scope=scope
        )
        lines = []
        for hit in matches[:8]:
            page = f" стр.{hit.page}" if hit.page else ""
            document_id = hit.ref.partition(":")[0]
            line = (
                f"document_id={document_id} section_id={hit.ref} | "
                f"path={self._clip(hit.path, 80)}{page}"
            )
            if hit.excerpt:
                read_scope = self._scope("read", [hit.section_id], 1)
                line += f" read_cursor={read_scope}:{hit.section_offset}:0"
                value = hit.excerpt.lower()
                index = value.find(query.lower())
                if index < 0:
                    index = max(0, value.find(query.lower().split()[0][:5]))
                start = max(0, index - 130)
                line += f"\nsource_ref={hit.source_ref} | " + hit.excerpt[start : start + 370]
            line = self._clip(line, self.CATALOG - self.RESERVED)
            if self.count("\n".join([*lines, line])) > self.CATALOG - self.RESERVED:
                break
            lines.append(line)
        if len(lines) < len(matches):
            return self._more("\n".join(lines), cursor_scope, offset + len(lines))
        return "\n".join(lines) or "Совпадений не найдено."
