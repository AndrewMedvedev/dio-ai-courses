from collections import defaultdict
from collections.abc import Callable
from hashlib import blake2s
from itertools import groupby
from uuid import UUID

from src.core.others import tokens_encoder
from src.courses.application.knowledge.document_search import (
    NEXT_CHARS,
    PREVIOUS_CHARS,
    extract_excerpt,
    prepare_query,
    select_neighbors,
)
from src.courses.application.knowledge.dtos import DocumentMatch, DocumentOutlineNode
from src.courses.application.knowledge.repos.document import DocumentRepository, SearchScope
from src.courses.domain.knowledge.entities import Document
from src.courses.domain.knowledge.enums import DocumentNodeType


class DocumentReader:
    CURSOR_PARTS = 3
    MAX_CURSOR_DIGITS = 9
    MIN_SUMMARY_TOKENS = 10
    CONTEXT_HITS = 2
    CATALOG = 1500
    OUTLINE = 2000
    CONTENT = 6000
    RESERVED = 64
    INVALID = (
        "Некорректный курсор. "
        "Для нового запроса или при изменении параметров используй cursor=start. "
        "Для продолжения скопируй next_cursor, не меняя другие параметры и их порядок."
    )

    EMPTY = "Нет доступных данных для этого запроса."

    def __init__(
        self,
        repo: DocumentRepository,
        owner_id: UUID,
        *,
        seen: set[str],
        navigation: dict[str, str] | None = None,
        mark_evidence: Callable[[str, str, str], str] | None = None,
    ) -> None:
        self.repo = repo
        self.owner_id = owner_id

        self.seen = seen
        self.mark_evidence = mark_evidence
        self.navigation = navigation if navigation is not None else {}

    @staticmethod
    def count(text: str) -> int:
        return len(tokens_encoder.encode(text, disallowed_special=()))

    def _scope(self, operation: str, refs: list[str] | None, mode: int) -> str:
        key = repr((self.owner_id, operation, refs, mode))
        return blake2s(key.encode(), digest_size=8).hexdigest()

    @classmethod
    def _start(cls, cursor: str | None, scope: str) -> tuple[int, int] | None:
        if cursor is None:
            return 0, 0

        parts = cursor.split(":")
        if len(parts) != cls.CURSOR_PARTS or parts[0] != scope:
            return None
        if not all(s.isdecimal() and len(s) <= cls.MAX_CURSOR_DIGITS for s in parts[1:]):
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

    def _catalog_line(self, doc: Document) -> str:
        tags = [doc.purpose] if doc.purpose != "general" else []
        if doc.is_required:
            tags.append("обязательный")
        if doc.warning:
            tags.append("⚠")
        title = self._clip(self._label(doc.title), 95)
        line = f"document_id={doc.ref} | title={title} · {doc.subtree_token_count}"
        if tags:
            line += " " + ", ".join(tags)
        return line

    async def list_documents(self, cursor: str | None) -> str:
        scope = self._scope("catalog", [], 0)
        start = self._start(cursor, scope)
        if start is None or start[1]:
            return self.INVALID
        offset = start[0]
        key = f"catalog:{scope}:{offset}"
        if key not in self.navigation:
            self.navigation[key] = await self._catalog_page(scope, offset)
        return self._show_page(key)

    def _show_page(self, key: str) -> str:
        page = self.navigation[key]
        if key not in self.seen or page == self.EMPTY:
            self.seen.add(key)
            return page
        last = page.rsplit("\n", 1)[-1]
        hint = last if last.startswith("next_cursor=") else "Это последняя страница."
        return f"Эту страницу ты уже получил.\n{hint}"

    async def _catalog_page(self, scope: str, offset: int) -> str:
        docs = await self.repo.get_catalog(self.owner_id, limit=251, offset=offset)
        if not docs:
            return self.EMPTY
        budget = self.CATALOG - self.RESERVED
        lines, extras = [], []
        used = 0
        for doc in docs:
            line = self._catalog_line(doc)
            used += self.count(line + "\n")
            if used > budget:
                break
            lines.append(line)
            extras.append(" · ".join(filter(None, (doc.warning, doc.summary))))
        if len(lines) < len(docs):
            return self._more("\n".join(lines), scope, offset + len(lines))
        share = (budget - used) // len(lines)
        if share >= self.MIN_SUMMARY_TOKENS:
            for i, extra in enumerate(extras):
                if extra:
                    lines[i] += " · " + self._clip(self._label(extra, 400), share - 3)
        tokens = sum(doc.subtree_token_count for doc in docs)
        lines.append(f"Конец каталога. На странице: {len(lines)} документов, {tokens} токенов.")
        return "\n".join(lines)

    def _outline_lines(self, rows: list[DocumentOutlineNode]) -> list[str]:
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
                kind = "section_id" if row.parent_node_id is not None else "document_id"
                line = (
                    f"{prefix}{kind}={row.ref} | title={title} · {row.subtree_token_count}{flags}"
                )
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
        return ordered

    async def get_outline(self, refs: list[str], depth: int | None, cursor: str | None) -> str:
        depth = depth or 1
        scope = self._scope("outline", refs, depth)
        start = self._start(cursor, scope)
        if start is None or start[1]:
            return self.INVALID
        offset = start[0]
        key = f"outline:{scope}:{offset}"
        if key in self.navigation:
            return self._show_page(key)
        roots = await self.repo.resolve(self.owner_id, refs, False)
        if not roots:
            return self.EMPTY
        ids = [node.id for node in roots]
        rows = await self.repo.get_outline(self.owner_id, ids, depth, limit=301, offset=offset)
        ordered = self._outline_lines(rows)
        text = "\n".join(ordered)
        if len(ordered) < len(rows):
            text = self._more(text, scope, offset + len(ordered))
        self.navigation[key] = text or self.EMPTY
        return self._show_page(key)

    def _passage(self, ref: str, title: str, text: str) -> str:
        self.seen.add(ref)
        return self.mark_evidence(ref, title, text) if self.mark_evidence else text

    async def read_blocks(self, refs: list[str], cursor: str | None) -> str:
        scope = self._scope("blocks", refs, 0)
        start = self._start(cursor, scope)
        refs = list(dict.fromkeys(refs))
        if start is None or start[0] >= len(refs):
            return self.INVALID
        nodes = await self.repo.resolve(self.owner_id, refs, False, include_text=True)
        blocks = {node.ref: node for node in nodes if node.node_type == DocumentNodeType.TEXT}
        missing = [ref for ref in refs if ref not in blocks]
        if not blocks:
            return "Нет доступных блоков. Используй source_ref из search_documents."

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
            parts.append(header + self._passage(node.ref, node.path + page, piece))
            if char + len(piece) < len(text):
                return self._more("\n".join(parts), scope, index, char + len(piece))
            remaining -= self.count(parts[-1]) + 2
            char = 0
        return "\n".join(parts)

    async def search_documents(
        self,
        queries: list[str],
        refs: list[str] | None,
        cursor: str | None,
        scope: SearchScope = "all",
    ) -> str:
        queries = list(dict.fromkeys(query.strip() for query in queries))
        if not queries or not all(queries):
            return "Укажи непустые поисковые запросы."
        cursor_scope = self._scope(f"search:{scope}:{queries!r}", refs, 0)
        start = self._start(cursor, cursor_scope)
        if start is None or start[1]:
            return self.INVALID
        offset = start[0]
        key = f"search:{cursor_scope}:{offset}"
        if key in self.navigation:
            return self._show_page(key)

        ids = None
        if refs is not None:
            ids = [n.id for n in await self.repo.resolve(self.owner_id, refs, True)]
            if not ids:
                return self.EMPTY

        size = max(6, len(queries) * 3)
        matches = await self.repo.search_documents(
            owner_id=self.owner_id,
            queries=[prepare_query(query) for query in queries],
            node_ids=ids,
            limit=size + 1,
            offset=offset,
            scope=scope,
            previous_chars=PREVIOUS_CHARS,
            next_chars=NEXT_CHARS,
        )
        if (
            not matches
            and ids is None
            and not offset
            and not self.seen
            and not await self.repo.get_catalog(self.owner_id, limit=1, offset=0)
        ):
            self.navigation[key] = "Каталог пуст: у пользователя нет доступных документов."
            return self._show_page(key)
        self.navigation[key] = self._format_matches(matches, queries, size, cursor_scope, offset)
        return self._show_page(key)

    def _format_matches(
        self,
        matches: list[DocumentMatch],
        queries: list[str],
        size: int,
        cursor_scope: str,
        offset: int,
    ) -> str:
        lines: list[str] = []
        last_path = ""
        budget = self.CATALOG - self.RESERVED
        consumed = 0
        for hit in matches[:size]:
            topics = sorted(hit.topics)
            fragment = hit.fragment
            excerpt = extract_excerpt(fragment.text, [queries[i - 1] for i in topics])
            marker = f"{fragment.ref}:{excerpt}"
            if marker in self.seen:
                consumed += 1
                continue
            page = f" стр.{fragment.page}" if fragment.page else ""
            path = "" if hit.path == last_path else self._clip(hit.path, 80) + "\n"
            header = f"{path}темы={topics} source_ref={fragment.ref}{page}\n"
            if lines and self.count(header + excerpt) > budget:
                break
            line = header + self._passage(fragment.ref, hit.path + page, excerpt)
            lines.append(line)
            budget -= self.count(line + "\n")
            consumed += 1
            self.seen.add(marker)
            last_path = hit.path

            if consumed <= self.CONTEXT_HITS:
                budget = self._add_context(hit, excerpt, queries, lines, budget)
        result = "\n".join(lines) or "Новых совпадений не найдено."
        if consumed < len(matches):
            return self._more(result, cursor_scope, offset + consumed)
        return result

    def _add_context(
        self, hit: DocumentMatch, excerpt: str, queries: list[str], lines: list[str], budget: int
    ) -> int:
        for label, neighbor in select_neighbors(hit, excerpt, queries):
            ref, number, text = neighbor.ref, neighbor.page, neighbor.text
            if not text or not ref or ref in self.seen:
                continue
            page = f" стр.{number}" if number else ""
            header = f"{label}: source_ref={ref}{page}\n"
            if self.count(header + text) <= budget // 4:
                context = header + self._passage(ref, hit.path + page, text)
                lines.append(context)
                budget -= self.count(context + "\n")
        return budget
