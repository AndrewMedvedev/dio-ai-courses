/// <reference types="node" />
/* eslint-disable @typescript-eslint/no-unsafe-call, @typescript-eslint/no-unsafe-return, @typescript-eslint/require-await */
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { act, create, type ReactTestRenderer } from 'react-test-renderer';
import {
  createAgentConversationKey,
  useAgentStore,
} from '@/entities/agent-chat';
import { saveStoredSession } from '@/shared/api/session';
import { LessonChatWorkspace } from './LessonChatWorkspace';

const originalFetch = globalThis.fetch;
const originalWindow = globalThis.window;
const originalDocument = globalThis.document;

function memoryStorage(): Storage {
  const values = new Map<string, string>();
  return {
    get length() {
      return values.size;
    },
    clear: () => values.clear(),
    getItem: (key) => values.get(key) ?? null,
    key: (index) => [...values.keys()][index] ?? null,
    removeItem: (key) => values.delete(key),
    setItem: (key, value) => values.set(key, value),
  };
}

function setupEnvironment() {
  const documentEvents = new Map<string, Set<EventListener>>();
  const windowEvents = new Map<string, Set<EventListener>>();
  let selectedText = 'Выбранная цитата';
  let selectedRoot:
    'theory' | 'outside' | 'input' | 'textarea' | 'contenteditable' = 'theory';
  let collapsed = false;
  const textNodes = {
    theory: {
      nodeType: 3,
      parentElement: { closest: () => null },
    } as unknown as Node,
    outside: {
      nodeType: 3,
      parentElement: { closest: () => null },
    } as unknown as Node,
    input: {
      nodeType: 3,
      parentElement: { closest: () => ({}) },
    } as unknown as Node,
    textarea: {
      nodeType: 3,
      parentElement: { closest: () => ({}) },
    } as unknown as Node,
    contenteditable: {
      nodeType: 3,
      parentElement: { closest: () => ({}) },
    } as unknown as Node,
  };
  const range = {
    get startContainer() {
      return textNodes[selectedRoot];
    },
    get endContainer() {
      return textNodes[selectedRoot];
    },
    get commonAncestorContainer() {
      return textNodes[selectedRoot];
    },
    startOffset: 0,
    endOffset: 1,
    getBoundingClientRect: () =>
      ({ left: 100, right: 180, top: 100, bottom: 120 }) as DOMRect,
  } as Range;
  const selection = {
    get isCollapsed() {
      return collapsed;
    },
    get rangeCount() {
      return collapsed ? 0 : 1;
    },
    getRangeAt: () => range,
    toString: () => selectedText,
    removeAllRanges: () => {
      collapsed = true;
    },
  } as unknown as Selection;
  const theoryRoot = {
    contains: (node: Node) =>
      node === textNodes.theory || node === textNodes.theory.parentElement,
  } as unknown as HTMLElement;
  const listeners = (map: Map<string, Set<EventListener>>) => ({
    addEventListener: (type: string, listener: EventListener) => {
      const entries = map.get(type) ?? new Set<EventListener>();
      entries.add(listener);
      map.set(type, entries);
    },
    removeEventListener: (type: string, listener: EventListener) => {
      map.get(type)?.delete(listener);
    },
  });
  const storage = memoryStorage();
  const viewport = {
    innerWidth: 1200,
    innerHeight: 800,
    localStorage: storage,
    location: new URL('http://localhost/'),
    getSelection: () => selection,
    requestAnimationFrame: (callback: FrameRequestCallback) => {
      callback(0);
      return 1;
    },
    cancelAnimationFrame: () => undefined,
    matchMedia: () => ({
      matches: true,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }),
    dispatchEvent: () => true,
    ...listeners(windowEvents),
  } as unknown as Window;
  const doc = {
    body: { style: {} },
    documentElement: { clientWidth: 1200 },
    activeElement: null,
    contains: () => true,
    querySelector: () => null,
    querySelectorAll: () => [],
    ...listeners(documentEvents),
  } as unknown as Document;
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: viewport,
  });
  Object.defineProperty(globalThis, 'document', {
    configurable: true,
    value: doc,
  });
  return {
    theoryRoot,
    setSelection(text: string, root: typeof selectedRoot) {
      selectedText = text;
      selectedRoot = root;
      collapsed = false;
    },
    selection,
    selectionChange() {
      for (const listener of documentEvents.get('selectionchange') ?? []) {
        listener(new Event('selectionchange'));
      }
    },
    documentEvent(type: string, event: Event) {
      for (const listener of documentEvents.get(type) ?? []) listener(event);
    },
    scroll() {
      for (const listener of windowEvents.get('scroll') ?? []) {
        listener(new Event('scroll'));
      }
    },
  };
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => {
    resolve = done;
  });
  return { promise, resolve };
}

async function flush() {
  await act(async () => {
    await new Promise<void>((resolve) => setTimeout(resolve, 0));
  });
}

function workspace(
  environment: ReturnType<typeof setupEnvironment>,
  chatKey: string,
  lessonId: string,
) {
  return (
    <LessonChatWorkspace
      chatEnabled
      chatKey={chatKey}
      selectionRootRef={{ current: environment.theoryRoot }}
      chatProps={{
        courseId: 'course-context-test',
        courseVersionId: 'version-context-test',
        lessonId,
        lessonTitle: lessonId,
        contentBlocks: [{ content_type: 'text', md_content: 'Теория' }],
      }}
    >
      <article />
    </LessonChatWorkspace>
  );
}

void test('workspace sends contextual prompt once after a busy request and retries without another user bubble', async () => {
  const environment = setupEnvironment();
  saveStoredSession({
    accessToken: 'context-test-token',
    expiresAt: Math.floor(Date.now() / 1000) + 3600,
  });
  const requests: Array<Record<string, unknown>> = [];
  const firstFetch = deferred<Response>();
  let fetchCount = 0;
  globalThis.fetch = async (_input, init) => {
    fetchCount += 1;
    if (typeof init?.body === 'string') {
      requests.push(JSON.parse(init.body) as Record<string, unknown>);
    }
    if (fetchCount === 1) return firstFetch.promise;
    if (fetchCount === 2)
      return new Response('temporary failure', { status: 500 });
    return Response.json({
      content: 'Фактический ответ',
      chat_id: 'context-chat',
    });
  };
  const conversationKey = createAgentConversationKey(
    'mentor',
    'course-context-test',
    'version-context-test:lesson-context-test',
  );
  const busyRequest = useAgentStore.getState().sendMessage({
    key: conversationKey,
    agent: 'mentor',
    courseId: 'course-context-test',
    versionId: 'version-context-test',
    content: 'Предыдущий запрос',
  });
  assert.equal(
    useAgentStore.getState().conversations[conversationKey]?.status,
    'loading',
  );
  let renderer!: ReactTestRenderer;
  try {
    await act(async () => {
      renderer = create(
        workspace(environment, 'lesson-context-test', 'lesson-context-test'),
      );
    });
    await act(async () => environment.selectionChange());
    await flush();
    const action = renderer.root.findByProps({
      'aria-label': 'Спросить ИИ о выделенном фрагменте',
    });
    await act(async () => action.props.onClick());
    assert.equal(fetchCount, 1);
    assert.equal(
      (environment.selection as unknown as { isCollapsed: boolean })
        .isCollapsed,
      true,
    );

    await act(async () => {
      firstFetch.resolve(
        Response.json({ content: 'Ответ предыдущего запроса' }),
      );
      await busyRequest;
    });
    await flush();
    assert.equal(fetchCount, 2);
    assert.equal(
      requests[1]?.content,
      'Объясни выделенный фрагмент простыми словами, как новичку. Сохрани основной смысл, поясни важные термины и добавь короткий пример, если он поможет разобраться. Не уходи за пределы темы фрагмента.\n\nВыделенный фрагмент:\n«Выбранная цитата»',
    );
    const retry = renderer.root.findByProps({ children: 'Повторить' });
    await act(async () => retry.props.onClick());
    await flush();
    assert.equal(fetchCount, 3);
    assert.deepEqual(requests[1], requests[2]);
    const userMessages =
      useAgentStore
        .getState()
        .conversations[conversationKey]?.messages.filter(
          (message) =>
            message.role === 'user' && message.text === requests[1].content,
        ) || [];
    if (userMessages.length !== 1) {
      throw new Error(
        JSON.stringify(
          useAgentStore.getState().conversations[conversationKey]?.messages,
        ),
      );
    }
    const assistantMessages =
      useAgentStore
        .getState()
        .conversations[conversationKey]?.messages.filter(
          (message) =>
            message.role === 'assistant' &&
            message.text === 'Фактический ответ',
        ) || [];
    assert.equal(assistantMessages.length, 1);

    environment.scroll();
    await flush();
    assert.equal(
      renderer.root.findAllByProps({
        'aria-label': 'Спросить ИИ о выделенном фрагменте',
      }).length,
      0,
    );
  } finally {
    if (renderer) act(() => renderer.unmount());
    globalThis.fetch = originalFetch;
    saveStoredSession(null);
    Object.defineProperty(globalThis, 'window', {
      configurable: true,
      value: originalWindow,
    });
    Object.defineProperty(globalThis, 'document', {
      configurable: true,
      value: originalDocument,
    });
    useAgentStore.setState({ conversations: {} });
  }
});

void test('workspace preserves outside and excluded selections and drops pending request on chat identity change', async () => {
  const environment = setupEnvironment();
  saveStoredSession({
    accessToken: 'context-test-token',
    expiresAt: Math.floor(Date.now() / 1000) + 3600,
  });
  const request = deferred<Response>();
  let fetchCount = 0;
  globalThis.fetch = async () => {
    fetchCount += 1;
    return request.promise;
  };
  let renderer!: ReactTestRenderer;
  try {
    const oldConversationKey = createAgentConversationKey(
      'mentor',
      'course-context-test',
      'version-context-test:lesson-old',
    );
    const busyRequest = useAgentStore.getState().sendMessage({
      key: oldConversationKey,
      agent: 'mentor',
      courseId: 'course-context-test',
      versionId: 'version-context-test',
      content: 'Предыдущий запрос',
    });
    await act(async () => {
      renderer = create(workspace(environment, 'lesson-old', 'lesson-old'));
    });
    for (const root of [
      'outside',
      'input',
      'textarea',
      'contenteditable',
    ] as const) {
      environment.setSelection('Не отправлять', root);
      await act(async () => environment.selectionChange());
      await flush();
      assert.equal(
        renderer.root.findAllByProps({
          'aria-label': 'Спросить ИИ о выделенном фрагменте',
        }).length,
        0,
      );
      assert.equal(
        (environment.selection as unknown as { isCollapsed: boolean })
          .isCollapsed,
        false,
      );
    }

    environment.setSelection('Цитата первого выбора', 'theory');
    await act(async () => environment.selectionChange());
    await flush();
    assert.equal(
      renderer.root.findAllByProps({
        'aria-label': 'Спросить ИИ о выделенном фрагменте',
      }).length,
      1,
    );
    await act(async () => {
      environment.documentEvent('pointerdown', new Event('pointerdown'));
    });
    await flush();
    assert.equal(
      (environment.selection as unknown as { isCollapsed: boolean })
        .isCollapsed,
      false,
    );
    environment.scroll();
    await flush();
    assert.equal(
      renderer.root.findAllByProps({
        'aria-label': 'Спросить ИИ о выделенном фрагменте',
      }).length,
      0,
    );
    environment.setSelection('Цитата первого выбора', 'theory');
    await act(async () => environment.selectionChange());
    await flush();
    assert.equal(
      renderer.root.findAllByProps({
        'aria-label': 'Спросить ИИ о выделенном фрагменте',
      }).length,
      1,
    );
    const escape = new Event('keydown') as KeyboardEvent;
    Object.defineProperty(escape, 'key', { value: 'Escape' });
    await act(async () => environment.documentEvent('keydown', escape));
    await flush();
    assert.equal(
      (environment.selection as unknown as { isCollapsed: boolean })
        .isCollapsed,
      false,
    );
    environment.setSelection('Цитата старого урока', 'theory');
    await act(async () => environment.selectionChange());
    await flush();
    const action = renderer.root.findByProps({
      'aria-label': 'Спросить ИИ о выделенном фрагменте',
    });
    await act(async () => action.props.onClick());
    await act(async () => {
      renderer.update(workspace(environment, 'lesson-new', 'lesson-new'));
    });
    await act(async () => {
      request.resolve(Response.json({ content: 'Ответ старого запроса' }));
      await busyRequest;
    });
    await flush();
    assert.equal(fetchCount, 1);
  } finally {
    if (renderer) act(() => renderer.unmount());
    globalThis.fetch = originalFetch;
    saveStoredSession(null);
    Object.defineProperty(globalThis, 'window', {
      configurable: true,
      value: originalWindow,
    });
    Object.defineProperty(globalThis, 'document', {
      configurable: true,
      value: originalDocument,
    });
    useAgentStore.setState({ conversations: {} });
  }
});

void test('workspace sends a targeted request from the Mermaid action', async () => {
  setupEnvironment();
  saveStoredSession({
    accessToken: 'context-test-token',
    expiresAt: Math.floor(Date.now() / 1000) + 3600,
  });
  let request: Record<string, unknown> | undefined;
  globalThis.fetch = async (_input, init) => {
    if (typeof init?.body === 'string') {
      request = JSON.parse(init.body) as Record<string, unknown>;
    }
    return Response.json({ content: 'Объяснение схемы' });
  };
  let renderer!: ReactTestRenderer;
  try {
    await act(async () => {
      renderer = create(
        <LessonChatWorkspace
          chatEnabled
          chatKey="diagram-lesson"
          chatProps={{
            courseId: 'course-context-test',
            courseVersionId: 'version-context-test',
            lessonId: 'diagram-lesson',
            contentBlocks: [
              {
                content_type: 'mermaid',
                title: 'Поток данных',
                md_content: 'flowchart TD\n A-->B',
              },
            ],
          }}
        >
          {({ askAboutDiagram }) => (
            <button
              type="button"
              onClick={() =>
                askAboutDiagram?.('flowchart TD\n A-->B', 2, 'Поток данных')
              }
            >
              Спросить ИИ о схеме
            </button>
          )}
        </LessonChatWorkspace>,
      );
    });
    const diagramAction = renderer.root.findByProps({
      children: 'Спросить ИИ о схеме',
    });
    await act(async () => diagramAction.props.onClick());
    await flush();
    assert.equal(
      request?.content,
      'Объясни Mermaid-схему «Поток данных» из блока 2 простыми словами. Сначала опиши общий смысл схемы, затем поясни её основные элементы и связи между ними. Не добавляй деталей, которых нет в схеме.\n\nИсходный код схемы:\n```mermaid\nflowchart TD\n A-->B\n```',
    );
    const conversationKey = createAgentConversationKey(
      'mentor',
      'course-context-test',
      'version-context-test:diagram-lesson',
    );
    const diagramMessage = useAgentStore
      .getState()
      .conversations[conversationKey]?.messages.find(
        (message) => message.role === 'user',
      );
    assert.equal(
      diagramMessage?.text,
      'Объясни Mermaid-схему «Поток данных» из блока 2 простыми словами. Сначала опиши общий смысл схемы, затем поясни её основные элементы и связи между ними. Не добавляй деталей, которых нет в схеме.',
    );
    assert.equal(diagramMessage?.requestContent, request?.content);
  } finally {
    await act(async () => renderer?.unmount());
    useAgentStore.setState({ conversations: {}, generations: {} });
    globalThis.fetch = originalFetch;
    saveStoredSession(null);
    Object.defineProperty(globalThis, 'window', {
      configurable: true,
      value: originalWindow,
    });
    Object.defineProperty(globalThis, 'document', {
      configurable: true,
      value: originalDocument,
    });
  }
});
