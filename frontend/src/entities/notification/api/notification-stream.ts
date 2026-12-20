import { apiFetch } from '@/shared/api';

export type NotificationStreamEvent = () => void;

export function parseSseChunk(
  buffer: string,
  onEvent: NotificationStreamEvent,
): string {
  let remainder = buffer;
  while (true) {
    const match = /\r?\n\r?\n/.exec(remainder);
    if (!match || match.index === undefined) break;
    const block = remainder.slice(0, match.index);
    remainder = remainder.slice(match.index + match[0].length);
    const data = block
      .split(/\r?\n/)
      .filter((line) => line.startsWith('data:'))
      .map((line) => line.slice(5).replace(/^ /, ''))
      .join('\n');
    if (data.trim()) onEvent();
  }
  return remainder;
}

export async function connectNotificationStream(
  signal: AbortSignal,
  onEvent: NotificationStreamEvent,
  onConnected?: () => void,
): Promise<void> {
  const response = await apiFetch(
    '/notifications/stream?page=1&size=50',
    { signal, headers: { Accept: 'text/event-stream' } },
    { clearOnUnauthorized: false },
  );
  if (response.status === 401 || response.status === 403) {
    const error = new Error('Notification stream is unauthorized');
    error.name = 'UnauthorizedError';
    throw error;
  }
  if (!response.ok)
    throw new Error(`Notification stream returned ${response.status}`);
  if (
    !response.headers
      .get('content-type')
      ?.toLowerCase()
      .includes('text/event-stream')
  ) {
    throw new Error('Notification stream returned an unexpected content type');
  }
  if (!response.body) throw new Error('Notification stream has no body');
  onConnected?.();

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  const cancelReader = () => void reader.cancel().catch(() => undefined);
  signal.addEventListener('abort', cancelReader, { once: true });
  let buffer = '';
  try {
    while (!signal.aborted) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer = parseSseChunk(
        buffer + decoder.decode(value, { stream: true }),
        onEvent,
      );
    }
  } finally {
    signal.removeEventListener('abort', cancelReader);
    await reader.cancel().catch(() => undefined);
  }
}
