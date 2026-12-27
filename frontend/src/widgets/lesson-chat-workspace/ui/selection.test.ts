/// <reference types="node" />
import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  buildDiagramContextMessage,
  buildLessonContextMessage,
  clearLessonSelection,
  positionSelectionPopover,
  readLessonSelection,
} from './selection';

function makeSelection({
  text = 'выбранный текст',
  collapsed = false,
  inside = true,
  inInput = false,
}: {
  text?: string;
  collapsed?: boolean;
  inside?: boolean;
  inInput?: boolean;
} = {}) {
  const element = {
    closest: (selector: string) =>
      inInput && selector.includes('textarea') ? ({} as Element) : null,
  };
  const textNode = {
    nodeType: 3,
    parentElement: element,
  } as unknown as Node;
  const outsideNode = { nodeType: 3 } as unknown as Node;
  const root = {
    contains: (node: Node) =>
      node === textNode || node === (element as unknown as Node),
  } as unknown as HTMLElement;
  const range = {
    startContainer: textNode,
    endContainer: inside ? textNode : outsideNode,
    commonAncestorContainer: textNode,
    getBoundingClientRect: () =>
      ({ left: 100, right: 180, top: 120, bottom: 140 }) as DOMRect,
  } as Range;
  const selection = {
    isCollapsed: collapsed,
    rangeCount: 1,
    getRangeAt: () => range,
    toString: () => text,
  } as unknown as Selection;
  return { root, selection };
}

void test('lesson selection accepts only non-collapsed text inside the theory root', () => {
  const selected = makeSelection();
  assert.equal(
    readLessonSelection(selected.selection, selected.root)?.text,
    'выбранный текст',
  );
  assert.equal(
    readLessonSelection(
      makeSelection({ collapsed: true }).selection,
      selected.root,
    ),
    null,
  );
  assert.equal(
    readLessonSelection(
      makeSelection({ inside: false }).selection,
      selected.root,
    ),
    null,
  );
  assert.equal(
    readLessonSelection(
      makeSelection({ text: '   ' }).selection,
      selected.root,
    ),
    null,
  );
  assert.equal(
    readLessonSelection(
      makeSelection({ inInput: true }).selection,
      selected.root,
    ),
    null,
  );
});

void test('clearing a committed selection prevents stale selectionchange and scroll reuse', () => {
  const selected = makeSelection();
  let collapsed = false;
  const selection = {
    get isCollapsed() {
      return collapsed;
    },
    get rangeCount() {
      return collapsed ? 0 : 1;
    },
    getRangeAt: (index: number) => selected.selection.getRangeAt(index),
    toString: () => selected.selection.toString(),
    removeAllRanges() {
      collapsed = true;
    },
  } as unknown as Selection;

  assert.equal(
    readLessonSelection(selection, selected.root)?.text,
    'выбранный текст',
  );
  clearLessonSelection(selection);
  assert.equal(readLessonSelection(selection, selected.root), null);
  assert.equal(readLessonSelection(selection, selected.root), null);
});

void test('context request keeps the complete selection and checks the final message length', () => {
  const content = buildLessonContextMessage('x'.repeat(9_970));
  assert.equal(
    content,
    `Объясни выделенный фрагмент простыми словами, как новичку. Сохрани основной смысл, поясни важные термины и добавь короткий пример, если он поможет разобраться. Не уходи за пределы темы фрагмента.\n\nВыделенный фрагмент:\n«${'x'.repeat(9_970)}»`,
  );
  assert.ok(content.length > 10_000);
  assert.equal(buildLessonContextMessage('короткий').length < 10_000, true);
});

void test('diagram context identifies the selected Mermaid block without exposing source in the prompt', () => {
  assert.equal(
    buildDiagramContextMessage('flowchart TD\\n A-->B', 3, 'Поток данных'),
    'Объясни Mermaid-схему «Поток данных» из блока 3 простыми словами. Сначала опиши общий смысл схемы, затем поясни её основные элементы и связи между ними. Не добавляй деталей, которых нет в схеме.\n\nИсходный код схемы:\n```mermaid\nflowchart TD\\n A-->B\n```',
  );
});

void test('selection popover stays in viewport and flips above when below is unavailable', () => {
  const viewport = { left: 0, top: 0, width: 320, height: 480 };
  const size = { width: 180, height: 48 };
  const rightEdge = positionSelectionPopover(
    { left: 280, right: 310, top: 410, bottom: 430 },
    size,
    viewport,
  );
  assert.equal(rightEdge.placement, 'above');
  assert.ok(rightEdge.left >= 8 && rightEdge.left + size.width <= 312);
  assert.ok(rightEdge.top >= 8 && rightEdge.top + size.height <= 472);

  const below = positionSelectionPopover(
    { left: 10, right: 60, top: 100, bottom: 120 },
    size,
    viewport,
  );
  assert.equal(below.placement, 'below');
  assert.ok(below.left >= 8);
});
