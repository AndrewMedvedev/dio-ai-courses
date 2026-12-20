import test from 'node:test';
import assert from 'node:assert/strict';
import { calls, requestBodyProvided, setResponder } from './fixtures/api';
import { searchUsers } from '../src/entities/user/api/user-api';

void test('user search POST sends only encoded filters in query and no body', async () => {
  setResponder(() => ({
    page: 1,
    size: 10,
    total: 1,
    total_pages: 1,
    items: [
      {
        id: 'u1',
        email: 'иван@example.com',
        username: null,
        fullName: null,
        avatarUrl: null,
        isActive: true,
      },
    ],
  }));
  const page = await searchUsers({
    email: 'иван@example.com',
    page: 1,
    size: 10,
  });
  assert.equal(calls[0].method, 'POST');
  assert.match(calls[0].path, /email=%D0%B8%D0%B2%D0%B0%D0%BD%40example\.com/);
  assert.equal(requestBodyProvided[0], false);
  assert.equal(page.items[0].username, '');
  assert.equal(page.items[0].fullName, '');
  assert.equal(page.items[0].avatarUrl, '');
});

void test('user search encodes username and full_name and normalizes empty pagination', async () => {
  setResponder(() => ({ items: [] }));
  const result = await searchUsers({
    username: 'иванов',
    fullName: 'Иванов Иван',
    page: 2,
    size: 5,
  });
  assert.match(calls[0].path, /username=%D0%B8%D0%B2%D0%B0%D0%BD%D0%BE%D0%B2/);
  assert.match(
    calls[0].path,
    /full_name=%D0%98%D0%B2%D0%B0%D0%BD%D0%BE%D0%B2\+%D0%98%D0%B2%D0%B0%D0%BD/,
  );
  assert.deepEqual(result.items, []);
  assert.equal(result.page, 2);
  assert.equal(result.size, 5);
  assert.equal(result.has_next, false);
});

void test('user search rejects empty filters without making a request', async () => {
  setResponder(() => ({}));
  await assert.rejects(searchUsers({}), /Укажите критерий/);
  assert.equal(calls.length, 0);
});
