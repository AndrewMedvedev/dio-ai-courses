export interface SelectionRect {
  left: number;
  right: number;
  top: number;
  bottom: number;
}

export interface ViewportRect {
  left: number;
  top: number;
  width: number;
  height: number;
}

export interface PopoverPosition {
  left: number;
  top: number;
  placement: 'above' | 'below';
}

export interface SelectionIdentity {
  startContainer: Node;
  startOffset: number;
  endContainer: Node;
  endOffset: number;
  text: string;
}

export function getSelectionIdentity(
  selection: Selection | null,
): SelectionIdentity | null {
  if (!selection || selection.isCollapsed || !selection.rangeCount) return null;
  const range = selection.getRangeAt(0);
  return {
    startContainer: range.startContainer,
    startOffset: range.startOffset,
    endContainer: range.endContainer,
    endOffset: range.endOffset,
    text: selection.toString(),
  };
}

export function sameSelectionIdentity(
  first: SelectionIdentity | null,
  second: SelectionIdentity | null,
): boolean {
  return Boolean(
    first &&
    second &&
    first.startContainer === second.startContainer &&
    first.startOffset === second.startOffset &&
    first.endContainer === second.endContainer &&
    first.endOffset === second.endOffset &&
    first.text === second.text,
  );
}

export function clearLessonSelection(selection: Selection | null): void {
  selection?.removeAllRanges();
}

function selectionElement(node: Node | null): Element | null {
  if (!node) return null;
  return node.nodeType === 1 ? (node as Element) : node.parentElement;
}

export function readLessonSelection(
  selection: Selection | null,
  root: HTMLElement | null,
): { text: string; rect: DOMRect } | null {
  if (!selection || !root || selection.isCollapsed || !selection.rangeCount)
    return null;

  const range = selection.getRangeAt(0);
  if (
    !root.contains(range.startContainer) ||
    !root.contains(range.endContainer) ||
    !root.contains(range.commonAncestorContainer)
  ) {
    return null;
  }

  const excluded =
    'input, textarea, select, [contenteditable]:not([contenteditable="false"])';
  if (
    selectionElement(range.startContainer)?.closest(excluded) ||
    selectionElement(range.endContainer)?.closest(excluded)
  ) {
    return null;
  }

  const text = selection.toString();
  if (!text.trim()) return null;
  return { text, rect: range.getBoundingClientRect() };
}

export function positionSelectionPopover(
  selection: SelectionRect,
  popover: { width: number; height: number },
  viewport: ViewportRect,
  margin = 8,
): PopoverPosition {
  const minLeft = viewport.left + margin;
  const maxLeft = Math.max(
    minLeft,
    viewport.left + viewport.width - popover.width - margin,
  );
  const left = Math.min(
    maxLeft,
    Math.max(minLeft, (selection.left + selection.right - popover.width) / 2),
  );
  const belowTop = selection.bottom + margin;
  const maxTop = Math.max(
    viewport.top + margin,
    viewport.top + viewport.height - popover.height - margin,
  );
  const placement =
    belowTop + popover.height <= maxTop + popover.height ? 'below' : 'above';
  const preferredTop =
    placement === 'below' ? belowTop : selection.top - popover.height - margin;

  return {
    left,
    top: Math.min(maxTop, Math.max(viewport.top + margin, preferredTop)),
    placement,
  };
}

export function buildLessonContextMessage(selection: string): string {
  return `Объясни выделенный фрагмент простыми словами, как новичку. Сохрани основной смысл, поясни важные термины и добавь короткий пример, если он поможет разобраться. Не уходи за пределы темы фрагмента.\n\nВыделенный фрагмент:\n«${selection}»`;
}

export function buildDiagramContextMessage(
  source: string,
  blockNumber: number,
  title?: string,
): string {
  return `${buildDiagramDisplayMessage(blockNumber, title)}\n\nИсходный код схемы:\n\`\`\`mermaid\n${source}\n\`\`\``;
}

export function buildDiagramDisplayMessage(
  blockNumber: number,
  title?: string,
): string {
  const diagramName = title ? ` «${title}»` : '';
  return `Объясни Mermaid-схему${diagramName} из блока ${blockNumber} простыми словами. Сначала опиши общий смысл схемы, затем поясни её основные элементы и связи между ними. Не добавляй деталей, которых нет в схеме.`;
}
