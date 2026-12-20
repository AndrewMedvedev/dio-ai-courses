/// <reference types="node" />
/* eslint-disable @typescript-eslint/require-await */
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createElement, useCallback, useEffect, useState } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { act, create, type ReactTestRenderer } from 'react-test-renderer';
import { saveStoredSession } from '@/shared/api';
import {
  connectNotificationStream,
  markNotificationRead,
  useUnreadCount,
} from '@/entities/notification';
import { NotificationPreview } from '@/widgets/header';
import { NotificationsPage } from '@/pages/notifications';

type Timer = { callback: () => void; delay: number; interval: boolean };
const originalFetch = globalThis.fetch;
const originalWindow = globalThis.window;
const originalDocument = globalThis.document;
const storage = new Map<string, string>();
const timers = new Map<number, Timer>();
let timerId = 0;
let countCalls = 0;
let streamCalls = 0;
let streamController: ReadableStreamDefaultController<Uint8Array> | null = null;
let streamCancelled = false;
let listCalls = 0;
let notifyHook: (() => void) | null = null;
const noop = () => undefined;

function setup() {
  timers.clear();
  countCalls = 0;
  streamCalls = 0;
  streamController = null;
  streamCancelled = false;
  listCalls = 0;
  storage.clear();
  const localStorage = {
    getItem: (key: string) => storage.get(key) ?? null,
    setItem: (key: string, value: string) => storage.set(key, value),
    removeItem: (key: string) => storage.delete(key),
    clear: () => storage.clear(),
    key: (index: number) => [...storage.keys()][index] ?? null,
    get length() {
      return storage.size;
    },
  };
  globalThis.window = {
    localStorage,
    setTimeout: (callback: TimerHandler, delay?: number) => {
      const id = ++timerId;
      timers.set(id, {
        callback: callback as () => void,
        delay: delay ?? 0,
        interval: false,
      });
      return id;
    },
    clearTimeout: (id: number) => {
      timers.delete(id);
    },
    setInterval: (callback: TimerHandler, delay?: number) => {
      const id = ++timerId;
      timers.set(id, {
        callback: callback as () => void,
        delay: delay ?? 0,
        interval: true,
      });
      return id;
    },
    clearInterval: (id: number) => {
      timers.delete(id);
    },
  } as unknown as Window & typeof globalThis;
  const listeners = new Map<string, Set<EventListener>>();
  globalThis.document = {
    hidden: false,
    addEventListener: (type: string, listener: EventListener) => {
      const group = listeners.get(type) ?? new Set<EventListener>();
      group.add(listener);
      listeners.set(type, group);
    },
    removeEventListener: (type: string, listener: EventListener) =>
      listeners.get(type)?.delete(listener),
    dispatchEvent: (event: Event) => {
      for (const listener of listeners.get(event.type) ?? []) listener(event);
      return true;
    },
  } as unknown as Document;
  saveStoredSession({
    accessToken: 'test-access',
    refreshToken: null,
    expiresAt: null,
    membershipId: 'm1',
    organizationId: 'org1',
  });
  globalThis.fetch = async (input, init) => {
    const url =
      typeof input === 'string'
        ? input
        : input instanceof URL
          ? input.href
          : input.url;
    if (url.endsWith('/notifications/unread-count')) {
      countCalls += 1;
      return Response.json({ unread_count: countCalls });
    }
    if (url.includes('/notifications/stream')) {
      streamCalls += 1;
      assert.equal(url, '/api/v1/notifications/stream?page=1&size=50');
      assert.equal(
        new Headers(init?.headers).get('authorization'),
        'Bearer test-access',
      );
      assert.equal(
        new Headers(init?.headers).get('accept'),
        'text/event-stream',
      );
      return new Response(
        new ReadableStream<Uint8Array>({
          start(controller) {
            streamController = controller;
          },
          cancel() {
            streamCancelled = true;
          },
        }),
        { status: 200, headers: { 'content-type': 'text/event-stream' } },
      );
    }
    if (url.includes('/notifications?page=')) {
      listCalls += 1;
      return Response.json({ items: [], total: 0, has_next: false });
    }
    if (url.includes('/notifications/') && init?.method === 'PATCH') {
      return Response.json({ id: 'n1', read: true });
    }
    throw new Error(`Unexpected request: ${url}`);
  };
}

function restore() {
  globalThis.fetch = originalFetch;
  globalThis.window = originalWindow;
  globalThis.document = originalDocument;
}

function fireTimer(delay: number) {
  const entry = [...timers.entries()].find(
    ([, timer]) => timer.delay === delay,
  );
  assert.ok(entry, `expected timer with ${delay}ms delay`);
  const [id, timer] = entry;
  if (!timer.interval) timers.delete(id);
  timer.callback();
}

function PreviewHarness() {
  const [revision, setRevision] = useState(0);
  const onNotification = useCallback(
    () => setRevision((value) => value + 1),
    [],
  );
  const count = useUnreadCount(true, revision, 'preview-scope', onNotification);
  return createElement(NotificationPreview, {
    href: '/notifications',
    count,
    revision,
    buttonClass: '',
  });
}

function PageHarness() {
  const [revision, setRevision] = useState(0);
  const onNotification = useCallback(
    () => setRevision((value) => value + 1),
    [],
  );
  useUnreadCount(true, revision, 'page-scope', onNotification);
  return createElement(NotificationsPage, {
    previewRevision: revision,
    onRead: () => undefined,
    onRefresh: () => setRevision((value) => value + 1),
  });
}

function Harness({
  enabled = true,
  context = 'scope-a',
  revision = 0,
  onNotification = noop,
}: {
  enabled?: boolean;
  context?: string;
  revision?: number;
  onNotification?: () => void;
}) {
  const [local, setLocal] = useState(0);
  const [eventRevision, setEventRevision] = useState(0);
  const value = useUnreadCount(
    enabled,
    revision + eventRevision,
    context,
    onNotification,
  );
  useEffect(() => {
    notifyHook = () => {
      setLocal((current) => current + 1);
      setEventRevision((current) => current + 1);
    };
    return () => {
      notifyHook = null;
    };
  }, []);
  return createElement('output', { 'data-count': value, 'data-local': local });
}

async function flush() {
  await act(async () => {
    await Promise.resolve();
    await Promise.resolve();
  });
}

void test('connectNotificationStream uses authorized URL and dispatches a stream event', async () => {
  setup();
  try {
    const abort = new AbortController();
    const event = new Promise<void>((resolve) => {
      void connectNotificationStream(abort.signal, resolve);
    });
    await flush();
    assert.equal(streamCalls, 1);
    streamController?.enqueue(new TextEncoder().encode('data: {bad}\n\n'));
    await event;
  } finally {
    restore();
  }
});

void test('hook makes one initial count request and no request without auth or in demo', async () => {
  setup();
  let renderer: ReactTestRenderer | undefined;
  try {
    act(() => {
      renderer = create(createElement(Harness));
    });

    await flush();

    assert.equal(countCalls, 1);
    assert.equal(streamCalls, 1);

    act(() => renderer?.update(createElement(Harness, { enabled: false })));

    assert.equal(streamCalls, 1);
    await act(async () => renderer?.unmount());
  } finally {
    restore();
  }
});

void test('50 streamed notifications coalesce into one revision update and one count request', async () => {
  setup();
  let renderer: ReactTestRenderer | undefined;
  try {
    act(() => {
      renderer = create(
        createElement(Harness, { onNotification: () => notifyHook?.() }),
      );
    });
    await flush();
    for (let index = 0; index < 50; index += 1)
      streamController?.enqueue(new TextEncoder().encode('data: {bad}\n\n'));
    await flush();
    fireTimer(100);
    await flush();
    await flush();
    assert.equal(countCalls, 2);
    assert.equal(renderer?.root.findByType('output').props['data-local'], 1);
    await act(async () => renderer?.unmount());
  } finally {
    restore();
  }
});

void test('closed preview does not load; opening it loads and subsequent SSE revision refreshes it', async () => {
  setup();
  let renderer: ReactTestRenderer | undefined;
  try {
    act(() => {
      renderer = create(
        createElement(MemoryRouter, null, createElement(PreviewHarness)),
      );
    });
    await flush();
    streamController?.enqueue(new TextEncoder().encode('data: {bad}\n\n'));
    await flush();
    fireTimer(100);
    await flush();
    assert.equal(listCalls, 0);
    const trigger = renderer?.root.findByProps({ title: 'Уведомления' });
    const click = trigger?.props.onClick as (() => void) | undefined;
    act(() => click?.());
    await flush();
    assert.equal(listCalls, 1);
    streamController?.enqueue(new TextEncoder().encode('data: {bad}\n\n'));
    await flush();
    fireTimer(100);
    await flush();
    assert.equal(listCalls, 2);
    act(() => renderer?.unmount());
  } finally {
    restore();
  }
});

void test('notifications page refreshes its current page from SSE revisions', async () => {
  setup();
  let renderer: ReactTestRenderer | undefined;
  try {
    act(() => {
      renderer = create(
        createElement(MemoryRouter, null, createElement(PageHarness)),
      );
    });
    await flush();
    assert.equal(listCalls, 1);
    streamController?.enqueue(new TextEncoder().encode('data: {bad}\n\n'));
    await flush();
    fireTimer(100);
    await flush();
    await flush();
    assert.equal(listCalls, 2);
    act(() => renderer?.unmount());
  } finally {
    restore();
  }
});

void test('reconnect without SSE events refreshes the unread count and open notifications page', async () => {
  setup();
  let renderer: ReactTestRenderer | undefined;
  try {
    act(() => {
      renderer = create(
        createElement(MemoryRouter, null, createElement(PageHarness)),
      );
    });
    await flush();
    assert.equal(listCalls, 1);
    streamController?.error(new Error('network'));
    await flush();
    fireTimer(1_000);
    await flush();
    assert.equal(listCalls, 1);
    assert.equal(
      [...timers.values()].some((timer) => timer.interval),
      false,
    );
    fireTimer(100);
    await flush();
    await flush();
    assert.equal(listCalls, 2);
    assert.equal(countCalls, 2);
    act(() => renderer?.unmount());
  } finally {
    restore();
  }
});

void test('network failure starts fallback polling and reconnect; restored SSE stops polling without duplicate visibility connection', async () => {
  setup();
  let renderer: ReactTestRenderer | undefined;
  try {
    act(() => {
      renderer = create(createElement(Harness));
    });
    const first = streamController;
    first?.error(new Error('network'));
    await flush();
    assert.ok(
      [...timers.values()].some(
        (timer) => timer.interval && timer.delay === 30_000,
      ),
    );
    fireTimer(1_000);
    await flush();
    assert.equal(streamCalls, 2);
    assert.equal(
      [...timers.values()].some((timer) => timer.interval),
      false,
    );
    document.dispatchEvent(new Event('visibilitychange'));
    assert.equal(streamCalls, 2);
    await act(async () => renderer?.unmount());
  } finally {
    restore();
  }
});

void test('401 and 403 stop reconnect and polling attempts', async () => {
  for (const status of [401, 403]) {
    setup();
    let renderer: ReactTestRenderer | undefined;
    globalThis.fetch = async (input) => {
      const url =
        typeof input === 'string'
          ? input
          : input instanceof URL
            ? input.href
            : input.url;
      if (url.includes('/unread-count')) {
        countCalls += 1;
        return Response.json({ unread_count: 0 });
      }
      return new Response(null, { status });
    };
    try {
      await act(async () => {
        renderer = create(createElement(Harness));
      });
      await flush();
      assert.equal(streamCalls, 0);
      assert.equal(timers.size, 0);
      await act(async () => renderer?.unmount());
    } finally {
      restore();
    }
  }
});

void test('PATCH read remains authorized and returns the updated notification', async () => {
  setup();
  try {
    const updated = await markNotificationRead('n1');
    assert.deepEqual(updated, { id: 'n1', read: true });
  } finally {
    restore();
  }
});

void test('scope change cancels old stream, ignores late response, and unmount clears timers', async () => {
  setup();
  let renderer: ReactTestRenderer | undefined;
  const pendingResponses: Array<(response: Response) => void> = [];
  const standardFetch = globalThis.fetch;
  try {
    globalThis.fetch = (input, init) => {
      const url =
        typeof input === 'string'
          ? input
          : input instanceof URL
            ? input.href
            : input.url;
      if (url.includes('/unread-count')) {
        return new Promise<Response>((resolve) => {
          pendingResponses.push(resolve);
        });
      }
      return standardFetch(input, init);
    };
    await act(async () => {
      renderer = create(createElement(Harness));
    });
    await act(async () =>
      renderer?.update(createElement(Harness, { context: 'scope-b' })),
    );
    pendingResponses[0]?.(Response.json({ unread_count: 99 }));
    pendingResponses[1]?.(Response.json({ unread_count: 1 }));
    await flush();
    assert.equal(renderer?.root.findByType('output').props['data-count'], 1);
    assert.notEqual(
      renderer?.root.findByType('output').props['data-count'],
      99,
    );
    assert.equal(streamCancelled, true);
    await act(async () => renderer?.unmount());
    assert.equal(timers.size, 0);
  } finally {
    restore();
  }
});
