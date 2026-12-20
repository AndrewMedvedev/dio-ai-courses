import test from 'node:test';
import assert from 'node:assert/strict';
import {
  calls,
  requestOptions,
  setResponder,
} from '../../../../tests/fixtures/api';
import { fetchFeedbacks, submitFeedback } from './feedback-api';

void test('feedback GET sends pagination, exact rating, dates and both sort directions without blank filters', async () => {
  setResponder(() => ({ items: [], total: 0 }));
  await fetchFeedbacks(
    {
      page: 2,
      size: 20,
      rating: 5,
      createdAfter: '2026-04-01T00:00:00.000Z',
      createdBefore: '2026-04-02T23:59:59.999Z',
      sort: 'created_at:desc',
    },
    new AbortController().signal,
  );
  await fetchFeedbacks(
    { page: 1, sort: 'created_at:asc' },
    new AbortController().signal,
  );
  assert.equal(
    calls[0].path,
    '/feedbacks?page=2&size=20&rating=5&createdAfter=2026-04-01T00%3A00%3A00.000Z&createdBefore=2026-04-02T23%3A59%3A59.999Z&sort=created_at%3Adesc',
  );
  assert.equal(
    calls[1].path,
    '/feedbacks?page=1&size=20&sort=created_at%3Aasc',
  );
});

void test('feedback POST remains available with the existing payload and response', async () => {
  const response = {
    id: 'f1',
    createdAt: '2026-04-01T12:00:00Z',
    updatedAt: '2026-04-01T12:00:00Z',
    userId: 'u1',
    email: 'user@example.com',
    rating: 5,
    comment: 'Great',
  };
  setResponder(() => response);
  const controller = new AbortController();
  assert.deepEqual(
    await submitFeedback(5, 'Great', controller.signal),
    response,
  );
  assert.equal(calls[0].method, 'POST');
  assert.equal(calls[0].path, '/feedbacks');
  assert.deepEqual(calls[0].body, { rating: 5, comment: 'Great' });
  assert.equal(requestOptions[0].signal, controller.signal);
  assert.equal(requestOptions[0].clearOnUnauthorized, false);
});
