/// <reference types="node" />
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { parseSseChunk } from './notification-stream';

void test('SSE parser buffers split UTF-8 data and dispatches multiple data events', () => {
  const received: string[] = [];
  let buffer = '';
  buffer = parseSseChunk(buffer + 'data: Прив', () => received.push('event'));
  buffer = parseSseChunk(
    buffer + 'ет\r\n\r\ndata: {bad}\n\ndata: third\n\n',
    () => received.push('event'),
  );
  assert.equal(buffer, '');
  assert.deepEqual(received, ['event', 'event', 'event']);
});

void test('SSE parser ignores heartbeat comments, empty events and events without data', () => {
  const received: string[] = [];
  const buffer = parseSseChunk(
    ': ping\n\n\nevent: notification\n\n\ndata:\n\n',
    () => received.push('event'),
  );
  assert.equal(buffer, '');
  assert.deepEqual(received, []);
});

void test('SSE parser retains partial event between chunks and accepts CRLF', () => {
  const received: string[] = [];
  let buffer = parseSseChunk('', () => received.push('event'));
  buffer = parseSseChunk(buffer + 'data: first\r\n', () =>
    received.push('event'),
  );
  assert.equal(received.length, 0);
  buffer = parseSseChunk(buffer + '\r\n', () => received.push('event'));
  assert.equal(received.length, 1);
  assert.equal(buffer, '');
});
