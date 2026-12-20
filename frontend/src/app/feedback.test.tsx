/// <reference types="node" />
import assert from 'node:assert/strict';
import { after, beforeEach, test } from 'node:test';
import { createElement, type ReactElement } from 'react';
import {
  act,
  create,
  type ReactTestRenderer,
  type ReactTestInstance,
} from 'react-test-renderer';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { ProtectedRoute } from '@/app/router';
import {
  useAppPermissions,
  usePermissionStore,
  useSessionStore,
} from '@/entities/session';
import { Header } from '@/widgets/header';
import { FeedbackPage } from '@/pages/feedback';

const originalFetch = globalThis.fetch;
const originalWindow = globalThis.window;
const entries: { url: string; init?: RequestInit }[] = [];
let respond: (url: string, init?: RequestInit) => Response | Promise<Response>;
const memory = new Map<string, string>();
const storage = {
  getItem: (key: string) => memory.get(key) ?? null,
  setItem: (key: string, value: string) => memory.set(key, value),
  removeItem: (key: string) => memory.delete(key),
  clear: () => memory.clear(),
  key: (index: number) => [...memory.keys()][index] ?? null,
  get length() {
    return memory.size;
  },
} as Storage;

globalThis.window = Object.assign(new EventTarget(), {
  localStorage: storage,
  location: new URL('http://localhost/feedbacks'),
  setTimeout,
  clearTimeout,
  setInterval,
  clearInterval,
}) as unknown as Window & typeof globalThis;
globalThis.fetch = async (input, init) => {
  const url =
    typeof input === 'string'
      ? input
      : input instanceof URL
        ? input.href
        : input.url;
  entries.push({ url, init });
  return await respond(url, init);
};

const tick = () => new Promise<void>((resolve) => setTimeout(resolve, 0));
async function render(element: ReactElement) {
  let renderer!: ReactTestRenderer;
  await act(async () => {
    renderer = create(element);
    await tick();
  });
  return renderer;
}
async function flush() {
  await act(tick);
}
function text(renderer: ReactTestRenderer) {
  return renderer.root
    .findAll((node) => typeof node.type === 'string')
    .flatMap((node) => node.children)
    .filter((child): child is string => typeof child === 'string')
    .join(' ');
}
function button(renderer: ReactTestRenderer, label: string) {
  return renderer.root.findAllByType('button').find((item) =>
    item.children
      .filter((child) => typeof child === 'string')
      .join('')
      .includes(label),
  )!;
}
function change(control: ReactTestInstance, value: string) {
  const onChange = control.props.onChange as (event: {
    target: { value: string };
  }) => void;
  onChange({ target: { value } });
}
function click(control: ReactTestInstance) {
  const onClick = control.props.onClick as (() => void) | undefined;
  onClick?.();
}
function ProfileNavigation() {
  const { canReadFeedback } = useAppPermissions();
  return createElement(
    MemoryRouter,
    null,
    createElement(Header, {
      theme: 'light',
      toggleTheme: () => {},
      collapsed: false,
      onToggleNavigation: () => {},
      canReadFeedback,
    }),
  );
}
function pageBehindPermission() {
  return createElement(
    MemoryRouter,
    { initialEntries: ['/feedbacks'] },
    createElement(
      Routes,
      null,
      createElement(Route, {
        path: '/feedbacks',
        element: createElement(
          ProtectedRoute,
          { permission: 'feedback.read' },
          createElement(FeedbackPage),
        ),
      }),
    ),
  );
}
function setup() {
  entries.length = 0;
  memory.set(
    'aicolab_session',
    JSON.stringify({
      accessToken: 'test-token',
      expiresAt: Math.floor(Date.now() / 1000) + 3600,
      membershipId: 'm1',
      organizationId: 'org1',
    }),
  );
  useSessionStore.setState({
    accessToken: 'test-token',
    expiresAt: Math.floor(Date.now() / 1000) + 3600,
    membershipId: 'm1',
    organizationId: 'org1',
    user: { id: 'u1' },
  });
  usePermissionStore.getState().setPermissions(['feedback.read']);
  respond = () => Response.json({ items: [], total: 0, has_next: false });
}
beforeEach(setup);
after(() => {
  globalThis.fetch = originalFetch;
  globalThis.window = originalWindow;
});

void test('protected route loads feedback only after feedback.read is loaded and permits authorized access', async () => {
  usePermissionStore.setState({ permissions: [], isLoaded: false });
  const renderer = await render(pageBehindPermission());
  assert.equal(entries.length, 0);
  assert.match(text(renderer), /Проверяем права доступа/);
  await act(async () => {
    renderer.unmount();
    await tick();
  });
  usePermissionStore.getState().setPermissions(['feedback.read']);
  const allowed = await render(pageBehindPermission());
  assert.ok(entries.some((entry) => entry.url.includes('/feedbacks?')));
  assert.match(text(allowed), /Отзывов пока нет/);
  const navigation = await render(createElement(ProfileNavigation));
  assert.ok(navigation.root.findAllByProps({ to: '/feedbacks' }).length > 0);
  await act(async () => {
    navigation.unmount();
    await tick();
  });
  await act(async () => {
    renderer.unmount();
    await tick();
  });
  await act(async () => {
    allowed.unmount();
    await tick();
  });
});

void test('denied route and profile navigation do not reveal the link or issue GET', async () => {
  usePermissionStore.getState().setPermissions([]);
  const renderer = await render(createElement(ProfileNavigation));
  assert.equal(renderer.root.findAllByProps({ to: '/feedbacks' }).length, 0);
  await act(async () => {
    renderer.unmount();
    await tick();
  });
  const denied = await render(pageBehindPermission());
  assert.match(text(denied), /Доступ ограничен/);
  assert.equal(entries.length, 0);
  await act(async () => {
    denied.unmount();
    await tick();
  });
});

void test('initial load renders author, rating, local date and expandable long comment without another GET', async () => {
  const comment = 'Очень длинный комментарий '.repeat(80);
  respond = () =>
    Response.json({
      items: [
        {
          id: 'f1',
          createdAt: '2026-03-04T10:30:00Z',
          updatedAt: '2026-03-04T10:30:00Z',
          userId: 'u1',
          email: 'person@example.com',
          rating: 4,
          comment,
        },
      ],
      total: 1,
      has_next: false,
    });
  const renderer = await render(createElement(FeedbackPage));
  assert.match(text(renderer), /person@example.com/);
  assert.equal(
    renderer.root.findAllByProps({ 'aria-label': 'Оценка: 4 из 5' }).length,
    1,
  );
  assert.match(text(renderer), /Комментарий/);
  assert.equal(entries.length, 1);
  const detail = renderer.root.findByType('details');
  assert.equal(detail.props.open, undefined);
  await act(async () => {
    click(detail.findByType('summary'));
    await tick();
  });
  assert.equal(entries.length, 1);
  assert.match(text(renderer), /Очень длинный комментарий/);
  await act(async () => {
    renderer.unmount();
    await tick();
  });
});

void test('server 403 is shown as a permission error', async () => {
  respond = () =>
    new Response(JSON.stringify({ detail: 'Forbidden' }), {
      status: 403,
      headers: { 'content-type': 'application/json' },
    });
  const renderer = await render(createElement(FeedbackPage));
  assert.match(text(renderer), /Доступ к отзывам запрещён/);
  assert.equal(
    renderer.root
      .findAllByType('button')
      .some((item) => item.children.includes('Повторить')),
    false,
  );
  await act(async () => {
    renderer.unmount();
    await tick();
  });
});

void test('empty results and loading errors expose retry, which performs another GET', async () => {
  let fail = true;
  respond = () =>
    fail
      ? new Response(null, { status: 500 })
      : Response.json({ items: [], total: 0, has_next: false });
  const renderer = await render(createElement(FeedbackPage));
  assert.match(text(renderer), /Не удалось загрузить отзывы/);
  fail = false;
  await act(async () => {
    click(button(renderer, 'Повторить'));
    await tick();
  });
  assert.match(text(renderer), /Отзывов пока нет/);
  assert.equal(entries.length, 2);
  await act(async () => {
    renderer.unmount();
    await tick();
  });
});

void test('rating, local date bounds and both sorting filters are sent to the server', async () => {
  const renderer = await render(createElement(FeedbackPage));
  change(renderer.root.findByProps({ 'aria-label': 'Оценка' }), '5');
  await flush();
  change(renderer.root.findByProps({ 'aria-label': 'Дата от' }), '2026-01-02');
  await flush();
  change(renderer.root.findByProps({ 'aria-label': 'Дата до' }), '2026-01-04');
  await flush();
  change(
    renderer.root.findByProps({ 'aria-label': 'Сортировка' }),
    'created_at:asc',
  );
  await flush();
  const last = new URL(entries.at(-1)!.url, 'http://localhost').searchParams;
  assert.equal(last.get('rating'), '5');
  assert.equal(last.get('createdAfter'), new Date(2026, 0, 2).toISOString());
  assert.equal(
    last.get('createdBefore'),
    new Date(2026, 0, 5, 0, 0, 0, -1).toISOString(),
  );
  assert.equal(last.get('sort'), 'created_at:asc');
  await act(async () => {
    renderer.unmount();
    await tick();
  });
});

void test('invalid date range makes no request and changing filters returns to page one', async () => {
  respond = () => Response.json({ items: [], total: 100, has_next: true });
  const renderer = await render(createElement(FeedbackPage));
  await act(async () => {
    click(button(renderer, 'Следующая'));
    await tick();
  });
  assert.match(entries.at(-1)!.url, /page=2/);
  change(renderer.root.findByProps({ 'aria-label': 'Дата от' }), '2026-02-10');
  await flush();
  const requestsBeforeInvalidRange = entries.length;
  change(renderer.root.findByProps({ 'aria-label': 'Дата до' }), '2026-02-01');
  await flush();
  assert.match(text(renderer), /не может быть позже/);
  assert.equal(entries.length, requestsBeforeInvalidRange);
  change(renderer.root.findByProps({ 'aria-label': 'Дата до' }), '2026-02-12');
  await flush();
  assert.match(entries.at(-1)!.url, /page=1/);
  await act(async () => {
    renderer.unmount();
    await tick();
  });
});

void test('reset applied filters fetches page one; reset at defaults preserves results and does not strand loading', async () => {
  const renderer = await render(createElement(FeedbackPage));
  change(renderer.root.findByProps({ 'aria-label': 'Оценка' }), '3');
  await flush();
  const filteredCount = entries.length;
  await act(async () => {
    click(button(renderer, 'Сбросить'));
    await tick();
  });
  assert.equal(entries.length, filteredCount + 1);
  assert.match(entries.at(-1)!.url, /page=1/);
  assert.match(text(renderer), /Отзывов пока нет/);
  const defaultCount = entries.length;
  await act(async () => {
    click(button(renderer, 'Сбросить'));
    await tick();
  });
  assert.equal(entries.length, defaultCount);
  assert.match(text(renderer), /Отзывов пока нет/);
  await act(async () => {
    renderer.unmount();
    await tick();
  });
});

void test('outdated request is aborted; token refresh preserves page and filters; scope switch clears old data', async () => {
  const releases: (() => void)[] = [];
  const seenSignals: AbortSignal[] = [];
  let sequence = 0;
  respond = (_url, init) => {
    sequence += 1;
    seenSignals.push(init?.signal as AbortSignal);
    const id = sequence;
    return new Promise<Response>((resolve) =>
      releases.push(() =>
        resolve(
          Response.json({
            items: [
              {
                id: `f${id}`,
                createdAt: '2026-01-01T00:00:00Z',
                updatedAt: '',
                userId: 'u1',
                email: `user${id}@example.com`,
                rating: 5,
                comment: 'ok',
              },
            ],
            total: 1,
            has_next: true,
          }),
        ),
      ),
    );
  };
  const renderer = await render(createElement(FeedbackPage));
  change(renderer.root.findByProps({ 'aria-label': 'Оценка' }), '5');
  await flush();
  assert.equal(seenSignals[0].aborted, true);
  await act(async () => {
    releases[1]();
    await tick();
  });
  assert.match(text(renderer), /user2@example.com/);
  await act(async () => {
    releases[0]();
    await tick();
  });
  assert.match(text(renderer), /user2@example.com/);
  await act(async () => {
    click(button(renderer, 'Следующая'));
    await tick();
  });
  assert.match(entries.at(-1)!.url, /page=2/);
  await act(async () => {
    releases[2]();
    await tick();
  });
  act(() => {
    useSessionStore.setState({ accessToken: 'renewed-token' });
  });
  await flush();
  assert.equal(entries.length, 3);
  await act(async () => {
    click(button(renderer, 'Следующая'));
    await tick();
  });
  assert.match(entries.at(-1)!.url, /page=3/);
  act(() => {
    useSessionStore.setState({ user: { id: 'u2' }, organizationId: 'org2' });
  });
  await flush();
  assert.doesNotMatch(text(renderer), /user2@example.com/);
  await act(async () => {
    renderer.unmount();
    await tick();
  });
});
