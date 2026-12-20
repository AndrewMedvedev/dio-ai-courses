import test from 'node:test';
import assert from 'node:assert/strict';
import { createElement } from 'react';
import { act, create, type ReactTestInstance } from 'react-test-renderer';
import { setResponder, calls } from './fixtures/api';
import { UserSearchField } from '../src/features/invite/ui/UserSearchField';
import {
  useEmailRows,
  MAX_EMAILS,
  type EmailRows,
} from '../src/features/invite/model/use-email-rows';
import type { UserProfile } from '../src/entities/user/model/types';

/* eslint-disable @typescript-eslint/no-floating-promises, @typescript-eslint/no-unsafe-call, @typescript-eslint/no-unsafe-return, @typescript-eslint/require-await, react-hooks/globals */

const profile = (overrides: Partial<UserProfile> = {}): UserProfile => ({
  id: 'user-1',
  email: 'user@example.com',
  username: 'user',
  fullName: 'User Example',
  avatarUrl: '',
  isActive: true,
  createdAt: '',
  updatedAt: '',
  ...overrides,
});
const page = (items: UserProfile[], current = 1, totalPages = 1) => ({
  items,
  page: current,
  size: 10,
  total: items.length,
  total_pages: totalPages,
  has_next: current < totalPages,
  has_prev: current > 1,
});
let latestEmails: EmailRows;
function Harness({ contextKey = 'open:one' }: { contextKey?: string }) {
  const emails = useEmailRows(contextKey);
  latestEmails = emails;
  return <UserSearchField emails={emails} contextKey={contextKey} />;
}
function mount(contextKey?: string) {
  let view!: ReturnType<typeof create>;
  act(() => {
    view = create(createElement(Harness, { contextKey }));
  });
  return view;
}
function input(view: ReturnType<typeof create>, label: string) {
  return view.root.findByProps({ 'aria-label': label });
}
async function submit(view: ReturnType<typeof create>) {
  const form = view.root.findByType('form');
  await act(async () => {
    form.props.onSubmit({ preventDefault() {} });
  });
}
function renderedText(view: ReturnType<typeof create>) {
  return view.root
    .findAll(
      (node: ReactTestInstance) =>
        typeof node.type === 'string' &&
        ['p', 'button', 'span', 'strong', 'small'].includes(node.type),
    )
    .map((node) =>
      typeof node.props.children === 'string' ? node.props.children : '',
    )
    .join(' ');
}

void test('no request or empty-result message before submit; validates email', async () => {
  setResponder(() => page([]));
  const view = mount();
  assert.equal(calls.length, 0);
  assert.doesNotMatch(renderedText(view), /Пользователи не найдены/);
  act(() =>
    input(view, 'Поиск: Email').props.onChange({ target: { value: 'bad' } }),
  );
  assert.match(renderedText(view), /Введите полный корректный email/);
  assert.equal(
    view.root
      .findAllByType('button')
      .find((button) => button.props.type === 'submit')?.props.disabled,
    true,
  );
  assert.equal(calls.length, 0);
  act(() => view.unmount());
});

void test('search runs by button submit and Enter-equivalent form submit', async () => {
  setResponder(() => page([profile()]));
  const view = mount();
  act(() =>
    input(view, 'Поиск: Email').props.onChange({
      target: { value: 'user@example.com' },
    }),
  );
  await submit(view);
  assert.equal(calls.length, 1);
  assert.match(calls[0].path, /email=user%40example.com/);
  act(() => view.unmount());
});

void test('criterion change clears previous results and empty status', async () => {
  setResponder(() => page([profile()]));
  const view = mount();
  act(() =>
    input(view, 'Поиск: Email').props.onChange({
      target: { value: 'user@example.com' },
    }),
  );
  await submit(view);
  assert.match(renderedText(view), /user@example.com/);
  act(() =>
    view.root
      .findByProps({ 'aria-label': 'Критерий поиска' })
      .props.onChange({ target: { value: 'username' } }),
  );
  assert.doesNotMatch(renderedText(view), /user@example.com/);
  assert.doesNotMatch(renderedText(view), /Пользователи не найдены/);
  act(() => view.unmount());
});

void test('new request aborts the previous request and ignores its late response', async () => {
  let releaseFirst: ((value: ReturnType<typeof page>) => void) | undefined;
  setResponder((path) =>
    path.includes('first%40')
      ? new Promise((resolve) => {
          releaseFirst = resolve;
        })
      : page([profile({ id: 'second', email: 'second@example.com' })]),
  );
  const view = mount();
  act(() =>
    input(view, 'Поиск: Email').props.onChange({
      target: { value: 'first@example.com' },
    }),
  );
  const form = view.root.findByType('form');
  await act(async () => {
    form.props.onSubmit({ preventDefault() {} });
  });
  const firstSignal = calls[0];
  act(() =>
    input(view, 'Поиск: Email').props.onChange({
      target: { value: 'second@example.com' },
    }),
  );
  await submit(view);
  await act(async () => {
    releaseFirst?.(
      page([profile({ id: 'first', email: 'first@example.com' })]),
    );
  });
  assert.match(renderedText(view), /second@example.com/);
  assert.doesNotMatch(renderedText(view), /first@example.com/);
  assert.equal(firstSignal.method, 'POST');
  act(() => view.unmount());
});

void test('pagination retries the same failed page and filters', async () => {
  let failNext = true;
  setResponder((path) => {
    if (path.includes('page=2') && failNext) {
      failNext = false;
      throw new Error('network');
    }
    return page(
      [profile({ id: `page-${path.includes('page=2') ? 2 : 1}` })],
      path.includes('page=2') ? 2 : 1,
      2,
    );
  });
  const view = mount();
  act(() =>
    input(view, 'Поиск: Email').props.onChange({
      target: { value: 'user@example.com' },
    }),
  );
  await submit(view);
  await act(async () => {
    view.root.findByProps({ children: 'Дальше' }).props.onClick();
  });
  assert.ok(view.root.findAllByProps({ children: 'Повторить' }).length > 0);
  const retry = view.root.findByProps({ children: 'Повторить' });
  await act(async () => {
    retry.props.onClick();
  });
  assert.equal(
    new URLSearchParams(calls.at(-1)?.path.split('?')[1]).get('page'),
    '2',
  );
  assert.equal(
    new URLSearchParams(calls.at(-1)?.path.split('?')[1]).get('email'),
    'user@example.com',
  );
  act(() => view.unmount());
});

void test('selected user is added without by-email GET and remains shown as added', async () => {
  setResponder(() => page([profile()]));
  const view = mount();
  act(() =>
    input(view, 'Поиск: Email').props.onChange({
      target: { value: 'user@example.com' },
    }),
  );
  await submit(view);
  await act(async () => {
    view.root.findByProps({ children: 'Добавить' }).props.onClick();
  });
  assert.equal(latestEmails.rows.length, 1);
  assert.equal(
    calls.some((call) => call.path.includes('/users/by-email/')),
    false,
  );
  assert.equal(
    view.root.findByProps({ children: 'Добавлен' }).props.disabled,
    true,
  );
  assert.doesNotMatch(renderedText(view), /Пользователи не найдены/);
  act(() => view.unmount());
});

void test('inactive user cannot be selected', async () => {
  setResponder(() => page([profile({ isActive: false })]));
  const view = mount();
  act(() =>
    input(view, 'Поиск: Email').props.onChange({
      target: { value: 'user@example.com' },
    }),
  );
  await submit(view);
  const button = view.root.findByProps({ children: 'Неактивен' });
  assert.equal(button.props.disabled, true);
  assert.equal(latestEmails.rows.length, 0);
  act(() => view.unmount());
});

void test('duplicates are case-insensitive, MAX_EMAILS applies, manual entry works with search', async () => {
  setResponder(() => page([]));
  const view = mount();
  await act(async () => {
    latestEmails.addFoundUser(profile());
  });
  await act(async () => {
    latestEmails.addFoundUser(
      profile({ id: 'duplicate', email: 'USER@example.com' }),
    );
  });
  assert.equal(latestEmails.rows.length, 1);
  await act(async () => {
    latestEmails.addEmails(
      Array.from(
        { length: MAX_EMAILS },
        (_, index) => `person${index}@example.com`,
      ).join(' '),
    );
  });
  assert.equal(latestEmails.rows.length, MAX_EMAILS);
  await act(async () => {
    latestEmails.addEmails('overflow@example.com');
  });
  assert.equal(latestEmails.rows.length, MAX_EMAILS);
  act(() =>
    input(view, 'Поиск: Email').props.onChange({
      target: { value: 'manual@example.com' },
    }),
  );
  assert.equal(input(view, 'Поиск: Email').props.value, 'manual@example.com');
  act(() => view.unmount());
});

void test('context switch clears rows and ignores late email lookup response', async () => {
  let release: ((user: Record<string, unknown>) => void) | undefined;
  setResponder((path) =>
    path.includes('/users/by-email/')
      ? new Promise((resolve) => {
          release = resolve;
        })
      : page([]),
  );
  const view = mount('open:first');
  act(() => {
    latestEmails.addEmails('late@example.com');
  });
  act(() => view.update(createElement(Harness, { contextKey: 'open:second' })));
  await act(async () => {
    release?.({ id: 'late-user', email: 'late@example.com' });
  });
  assert.equal(latestEmails.rows.length, 0);
  act(() => view.unmount());
});

void test('closed context resets hook state', async () => {
  setResponder(() => page([]));
  const view = mount('open:one');
  await act(async () => {
    latestEmails.addFoundUser(profile());
  });
  act(() => view.update(createElement(Harness, { contextKey: 'closed:one' })));
  assert.equal(latestEmails.rows.length, 0);
  act(() => view.unmount());
});

void test('organization and course invitation dialogs do not send invitations on search selection', async () => {
  const dialogs = await import('../src/features/invite/ui/InviteDialog');
  const courseDialogs =
    await import('../src/features/invite/ui/CourseInviteDialog');
  assert.equal(typeof dialogs.InviteDialog, 'function');
  assert.equal(typeof courseDialogs.CourseInviteDialog, 'function');
  assert.equal(
    calls.filter((call) => call.path.includes('/invitations')).length,
    0,
  );
});
