/// <reference types="node" />
/* eslint-disable @typescript-eslint/no-unsafe-call, @typescript-eslint/no-unsafe-assignment, @typescript-eslint/no-unsafe-return, @typescript-eslint/no-unsafe-argument, @typescript-eslint/require-await */
import assert from 'node:assert/strict';
import { afterEach, test } from 'node:test';
import {
  act,
  create,
  type ReactTestInstance,
  type ReactTestRenderer,
} from 'react-test-renderer';
import { MemoryRouter } from 'react-router-dom';
import { indexedDB } from 'fake-indexeddb';
import { CreatorChatView } from './CreatorChatView';
import {
  getDocumentsLibrary,
  saveDocument,
  type LibraryItem,
} from '@/shared/api';
import { DocumentLibraryDialog } from './DocumentLibraryDialog';
import { saveStoredSession } from '@/shared/api/session';

const originalFetch = globalThis.fetch;
const originalWindow = globalThis.window;
const originalDocument = globalThis.document;

const storage = new Map<string, string>();
const localStorageMock: Storage = {
  get length() {
    return storage.size;
  },
  clear: () => storage.clear(),
  getItem: (key) => storage.get(key) ?? null,
  key: (index) => [...storage.keys()][index] ?? null,
  removeItem: (key) => {
    storage.delete(key);
  },
  setItem: (key, value) => {
    storage.set(key, value);
  },
};
const responses: Array<Response | Error> = [];
const requests: Array<{
  url: string;
  signal: AbortSignal | null;
  body?: BodyInit | null;
}> = [];

afterEach(() => {
  globalThis.fetch = originalFetch;
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: originalWindow,
  });
  Object.defineProperty(globalThis, 'document', {
    configurable: true,
    value: originalDocument,
  });
  storage.clear();
  saveStoredSession(null);
  responses.length = 0;
  requests.length = 0;
});

function mockTransport() {
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: { localStorage: localStorageMock },
  });
  saveStoredSession({
    accessToken: 'test-token',
    expiresAt: Math.floor(Date.now() / 1000) + 3600,
  });
  globalThis.fetch = (input, init) => {
    requests.push({
      url:
        typeof input === 'string'
          ? input
          : input instanceof URL
            ? input.href
            : input.url,
      signal: init?.signal ?? null,
      body: init?.body,
    });
    const response = responses.shift();
    if (!response) return Promise.reject(new Error('Unexpected request'));
    return response instanceof Error
      ? Promise.reject(response)
      : Promise.resolve(response);
  };
}

const dto = (id: string, title: string | null = id) => ({
  document_id: id,
  title,
  purpose: 'theory' as const,
  priority: 60,
  is_required: true,
});

function setupDialogEnvironment() {
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: {
      localStorage: localStorageMock,
      location: new URL('http://localhost/'),
      requestAnimationFrame: (callback: FrameRequestCallback) => callback(0),
      cancelAnimationFrame: () => undefined,
      setTimeout,
      clearTimeout,
      setInterval,
      clearInterval,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
      dispatchEvent: () => true,
    },
  });
  Object.defineProperty(globalThis, 'document', {
    configurable: true,
    value: {
      activeElement: null,
      body: { style: {} },
      querySelector: () => null,
    },
  });
  Object.defineProperty(globalThis, 'indexedDB', {
    configurable: true,
    value: indexedDB,
  });
}

function button(renderer: ReactTestRenderer, label: string) {
  return renderer.root.findAllByType('button').find(
    (item) =>
      item.props['aria-label'] === label ||
      item.children
        .filter((child): child is string => typeof child === 'string')
        .join('')
        .includes(label),
  );
}

function fire(instance: ReactTestInstance, name: string, value?: unknown) {
  const handler: unknown = instance.props[name];
  if (typeof handler !== 'function') throw new Error(`Missing ${name} handler`);
  return Reflect.apply(handler, undefined, value === undefined ? [] : [value]);
}

async function runAct(callback: () => void) {
  await act(async () => {
    callback();
    await Promise.resolve();
  });
}

async function renderDialog(
  onConfirm: (items: LibraryItem[]) => void = () => undefined,
  scope = 'scope-a',
) {
  setupDialogEnvironment();
  let renderer!: ReactTestRenderer;
  await act(async () => {
    renderer = create(
      <DocumentLibraryDialog
        scope={scope}
        onCancel={() => undefined}
        onConfirm={onConfirm}
      />,
    );
  });
  return renderer;
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

async function resolveFetch(
  request: ReturnType<typeof deferred<Response>>,
  body: unknown,
) {
  await act(async () => {
    request.resolve(Response.json(body));
    await request.promise;
  });
}

void test('library API maps backend array, snake_case and null title using offset/limit', async () => {
  mockTransport();
  responses.push(Response.json([dto('doc-a', null)]));
  assert.deepEqual(await getDocumentsLibrary({ offset: 50, limit: 25 }), [
    {
      documentId: 'doc-a',
      title: null,
      purpose: 'theory',
      priority: 60,
      isRequired: true,
    },
  ]);
  assert.match(requests[0].url, /\/documents\/\?offset=50&limit=25$/);
});

void test('library API returns an empty list and passes AbortSignal', async () => {
  mockTransport();
  const controller = new AbortController();
  responses.push(Response.json([]));
  assert.deepEqual(
    await getDocumentsLibrary({ signal: controller.signal }),
    [],
  );
  assert.equal(requests[0].signal, controller.signal);
});

void test('library API surfaces failed response', async () => {
  mockTransport();
  responses.push(new Response('unavailable', { status: 503 }));
  await assert.rejects(
    getDocumentsLibrary(),
    /Сервис не смог обработать запрос/,
  );
});

void test('saveDocument returns typed upload response with a non-empty warning', async () => {
  mockTransport();
  responses.push(
    Response.json(
      {
        message: 'Файл загружен',
        document_id: 'server-id',
        warning: 'Часть текста не распознана',
      },
      { status: 201 },
    ),
  );
  const file = new File(['text'], 'notes.txt', { type: 'text/plain' });
  assert.deepEqual(await saveDocument(file), {
    message: 'Файл загружен',
    document_id: 'server-id',
    warning: 'Часть текста не распознана',
  });
  assert.equal(requests[0].url, '/api/v1/documents/upload');
});

void test('dialog loads first page, allows multiple selection and deselection', async () => {
  mockTransport();
  responses.push(Response.json([dto('a', 'Alpha'), dto('b', 'Beta')]));
  const confirmed: string[][] = [];
  const renderer = await renderDialog((items) =>
    confirmed.push(items.map((item) => item.documentId)),
  );
  try {
    assert.match(requests[0].url, /offset=0&limit=50$/);
    const inputs = renderer.root.findAllByType('input');
    await runAct(() => {
      fire(inputs[0], 'onChange');
      fire(inputs[1], 'onChange');
    });
    assert.equal(
      renderer.root
        .findAllByType('input')
        .filter((input) => input.props.checked).length,
      2,
    );
    await act(async () => {
      renderer.root.findAllByType('input')[0].props.onChange();
    });
    assert.equal(
      renderer.root
        .findAllByType('input')
        .filter((input) => input.props.checked).length,
      1,
    );
    await act(async () => {
      button(renderer, 'Добавить выбранные')?.props.onClick();
    });
    assert.deepEqual(confirmed, [['b']]);
  } finally {
    act(() => renderer.unmount());
  }
});

void test('pagination preserves selection and removes duplicate document ids', async () => {
  mockTransport();
  responses.push(
    Response.json([
      dto('a', 'Alpha'),
      ...Array.from({ length: 49 }, (_, index) => dto(`first-${index}`)),
    ]),
  );
  responses.push(
    Response.json([dto('a', 'Alpha duplicate'), dto('b', 'Beta')]),
  );
  const renderer = await renderDialog();
  try {
    await act(async () => {
      renderer.root.findAllByType('input')[0].props.onChange();
    });
    await act(async () => {
      button(renderer, 'Показать ещё')?.props.onClick();
    });
    assert.match(requests[1].url, /offset=50&limit=50$/);
    assert.equal(renderer.root.findAllByType('input').length, 51);
    assert.equal(renderer.root.findAllByType('input')[0].props.checked, true);
  } finally {
    act(() => renderer.unmount());
  }
});

void test('failed next page retries the same offset and retains the first page', async () => {
  mockTransport();
  responses.push(
    Response.json(Array.from({ length: 50 }, (_, index) => dto(`d-${index}`))),
  );
  responses.push(new Error('network down'));
  responses.push(Response.json([dto('next')]));
  const renderer = await renderDialog();
  try {
    await act(async () => {
      renderer.root.findAllByType('input')[0].props.onChange();
    });
    await act(async () => {
      button(renderer, 'Показать ещё')?.props.onClick();
    });
    assert.match(requests[1].url, /offset=50&limit=50$/);
    await act(async () => {
      button(renderer, 'Повторить')?.props.onClick();
    });
    assert.match(requests[2].url, /offset=50&limit=50$/);
    assert.equal(renderer.root.findAllByType('input').length, 51);
    assert.equal(renderer.root.findAllByType('input')[0].props.checked, true);
  } finally {
    act(() => renderer.unmount());
  }
});

void test('two quick load-more clicks issue only one request', async () => {
  mockTransport();
  const first = deferred<Response>();
  const second = deferred<Response>();
  let count = 0;
  globalThis.fetch = (input, init) => {
    requests.push({
      url:
        typeof input === 'string'
          ? input
          : input instanceof URL
            ? input.href
            : input.url,
      signal: init?.signal ?? null,
    });
    count += 1;
    return count === 1 ? first.promise : second.promise;
  };
  const renderer = await renderDialog();
  try {
    await resolveFetch(
      first,
      Array.from({ length: 50 }, (_, index) => dto(`d-${index}`)),
    );
    const more = button(renderer, 'Показать ещё');
    assert.ok(more);
    await act(async () => {
      more.props.onClick();
      more.props.onClick();
    });
    assert.equal(requests.length, 2);
    await resolveFetch(second, [dto('next')]);
  } finally {
    act(() => renderer.unmount());
  }
});

void test('closing the dialog aborts its active library request', async () => {
  mockTransport();
  const pending = deferred<Response>();
  globalThis.fetch = (input, init) => {
    requests.push({
      url:
        typeof input === 'string'
          ? input
          : input instanceof URL
            ? input.href
            : input.url,
      signal: init?.signal ?? null,
    });
    return pending.promise;
  };
  setupDialogEnvironment();
  let renderer!: ReactTestRenderer;
  await act(async () => {
    renderer = create(
      <DocumentLibraryDialog
        scope="scope-a"
        onCancel={() => undefined}
        onConfirm={() => undefined}
      />,
    );
  });
  const signal = requests[0].signal;
  act(() => renderer.unmount());
  assert.equal(signal?.aborted, true);
});

void test('CreatorChatView keeps draft text, deduplicates selected names and cancels without changes', async () => {
  mockTransport();
  responses.push(Response.json([dto('a', 'Alpha')]));
  responses.push(Response.json([dto('a', 'Alpha'), dto('b', 'Beta')]));
  setupDialogEnvironment();
  let renderer!: ReactTestRenderer;
  await act(async () => {
    renderer = create(
      <MemoryRouter>
        <CreatorChatView />
      </MemoryRouter>,
    );
  });
  try {
    const textarea = renderer.root.findByType('textarea');
    act(() => {
      textarea.props.onChange({ target: { value: 'My course brief' } });
    });
    await act(async () => {
      button(renderer, 'Выбрать из библиотеки')?.props.onClick();
    });
    await act(async () => {
      renderer.root
        .findAllByType('input')
        .find((input) => input.props.type === 'checkbox')
        ?.props.onChange();
    });
    await act(async () => {
      button(renderer, 'Добавить выбранные')?.props.onClick();
    });
    assert.match(
      renderer.root.findByType('textarea').props.value,
      /My course brief/,
    );
    await act(async () => {
      button(renderer, 'Выбрать из библиотеки')?.props.onClick();
    });
    await act(async () => {
      renderer.root
        .findAllByType('input')
        .filter((input) => input.props.type === 'checkbox')
        .forEach((input) => input.props.onChange());
    });
    await act(async () => {
      button(renderer, 'Добавить выбранные')?.props.onClick();
    });
    const draft = renderer.root.findByType('textarea').props.value as string;
    assert.match(draft, /библиотеки:\n— Alpha/);
    assert.equal((draft.match(/— Alpha/g) || []).length, 1);
    assert.equal((draft.match(/— Beta/g) || []).length, 1);
    await act(async () => {
      button(renderer, 'Выбрать из библиотеки')?.props.onClick();
    });
    const beforeCancel = renderer.root.findByType('textarea').props.value;
    await act(async () => {
      button(renderer, 'Отмена')?.props.onClick();
    });
    assert.equal(
      renderer.root.findByType('textarea').props.value,
      beforeCancel,
    );
    assert.equal(
      requests.some((request) => request.url.endsWith('/documents/upload')),
      false,
    );
  } finally {
    act(() => renderer.unmount());
  }
});

void test('CreatorChatView retries only failed local files and treats upload warnings as success', async () => {
  mockTransport();
  responses.push(
    Response.json(
      { message: 'uploaded', document_id: 'server-a', warning: 'OCR warning' },
      { status: 201 },
    ),
    new Error('upload failed'),
    Response.json(
      { message: 'uploaded', document_id: 'server-b', warning: '' },
      { status: 201 },
    ),
    Response.json({ content: 'Материалы приняты' }),
  );
  setupDialogEnvironment();
  let renderer!: ReactTestRenderer;
  await act(async () => {
    renderer = create(
      <MemoryRouter>
        <CreatorChatView />
      </MemoryRouter>,
    );
  });
  try {
    const fileInput = renderer.root
      .findAllByType('input')
      .find((input) => input.props.type === 'file');
    assert.ok(fileInput);
    const files = [new File(['a'], 'first.txt'), new File(['b'], 'second.txt')];
    await act(async () => {
      fileInput.props.onChange({ target: { files, value: 'files' } });
    });
    await act(async () => {
      renderer.root
        .findByType('textarea')
        .props.onChange({ target: { value: 'Create a course' } });
    });
    const send = button(renderer, 'Отправить');
    assert.ok(send);
    await act(async () => {
      await send.props.onClick();
    });
    const uploadsAfterFirstTry = requests.filter((request) =>
      request.url.endsWith('/documents/upload'),
    );
    assert.equal(uploadsAfterFirstTry.length, 2);
    assert.deepEqual(
      uploadsAfterFirstTry.map(
        (request) => ((request.body as FormData).get('file') as File).name,
      ),
      ['first.txt', 'second.txt'],
    );
    assert.match(JSON.stringify(renderer.toJSON()), /OCR warning/);
    await act(async () => {
      await button(renderer, 'Повторить загрузку')?.props.onClick();
    });
    const allUploads = requests.filter((request) =>
      request.url.endsWith('/documents/upload'),
    );
    assert.equal(allUploads.length, 3);
    assert.equal(
      (allUploads[2].body as FormData).get('file') instanceof File,
      true,
    );
    assert.equal(
      ((allUploads[2].body as FormData).get('file') as File).name,
      'second.txt',
    );
    assert.deepEqual(
      allUploads.map(
        (request) => ((request.body as FormData).get('file') as File).name,
      ),
      ['first.txt', 'second.txt', 'second.txt'],
    );
    assert.equal(
      JSON.stringify(renderer.toJSON()).includes('Ошибка загрузки'),
      false,
    );
  } finally {
    act(() => renderer.unmount());
  }
});

void test('scope change hides the previous catalog before the new response', async () => {
  mockTransport();
  responses.push(Response.json([dto('old-doc', 'Old context')]));
  const renderer = await renderDialog();
  const next = deferred<Response>();
  globalThis.fetch = (input, init) => {
    requests.push({
      url:
        typeof input === 'string'
          ? input
          : input instanceof URL
            ? input.href
            : input.url,
      signal: init?.signal ?? null,
    });
    return next.promise;
  };
  try {
    await act(async () => {
      renderer.update(
        <DocumentLibraryDialog
          scope="scope-b"
          onCancel={() => undefined}
          onConfirm={() => undefined}
        />,
      );
    });
    assert.doesNotMatch(JSON.stringify(renderer.toJSON()), /Old context/);
    await resolveFetch(next, [dto('new-doc', 'New context')]);
    assert.match(JSON.stringify(renderer.toJSON()), /New context/);
  } finally {
    act(() => renderer.unmount());
  }
});

void test('scope replacement ignores a late response from the previous context', async () => {
  mockTransport();
  const oldRequest = deferred<Response>();
  const newRequest = deferred<Response>();
  globalThis.fetch = (input, init) => {
    requests.push({
      url:
        typeof input === 'string'
          ? input
          : input instanceof URL
            ? input.href
            : input.url,
      signal: init?.signal ?? null,
    });
    return requests.length === 1 ? oldRequest.promise : newRequest.promise;
  };
  setupDialogEnvironment();
  let renderer!: ReactTestRenderer;
  await act(async () => {
    renderer = create(
      <DocumentLibraryDialog
        scope="scope-a"
        onCancel={() => undefined}
        onConfirm={() => undefined}
      />,
    );
  });
  try {
    await act(async () => {
      renderer.update(
        <DocumentLibraryDialog
          scope="scope-b"
          onCancel={() => undefined}
          onConfirm={() => undefined}
        />,
      );
    });
    await resolveFetch(newRequest, [dto('new-user-doc', 'New user')]);
    await resolveFetch(oldRequest, [dto('old-user-doc', 'Old user')]);
    assert.match(JSON.stringify(renderer.toJSON()), /New user/);
    assert.doesNotMatch(JSON.stringify(renderer.toJSON()), /Old user/);
  } finally {
    act(() => renderer.unmount());
  }
});
