/// <reference types="node" />
import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  canStartContextualRequest,
  contextualRequestKey,
  type ContextualRequestIdentity,
} from './contextual-request';

const request: ContextualRequestIdentity = {
  id: 1,
  content: 'Объяснить проще\n\nВыделенный фрагмент:\n«цитата»',
  conversationKey: 'mentor:course:version:lesson',
  chatInstanceKey: 'lesson-instance',
};

function eligible(
  overrides: Partial<Parameters<typeof canStartContextualRequest>[0]> = {},
) {
  return canStartContextualRequest({
    request,
    conversationKey: request.conversationKey,
    chatInstanceKey: request.chatInstanceKey,
    isOpen: true,
    isBusy: false,
    hasCourseIds: true,
    handledRequestKey: null,
    ...overrides,
  });
}

void test('contextual request remains pending while another request is active', () => {
  assert.equal(eligible({ isBusy: true }), false);
  assert.equal(eligible(), true);
});

void test('contextual request cannot cross a lesson, chat instance, or course version', () => {
  assert.equal(
    eligible({ conversationKey: 'mentor:course:other-version:lesson' }),
    false,
  );
  assert.equal(
    eligible({ conversationKey: 'mentor:course:version:other-lesson' }),
    false,
  );
  assert.equal(eligible({ chatInstanceKey: 'different-instance' }), false);
});

void test('contextual request stays pending when course identifiers are unavailable', () => {
  assert.equal(eligible({ hasCourseIds: false }), false);
});

void test('a started contextual request is not eligible after rerender', () => {
  const key = contextualRequestKey(request);
  assert.equal(eligible({ handledRequestKey: key }), false);
  assert.equal(eligible({ handledRequestKey: null }), true);
});
