import { asRecord, asRecords } from '@/shared/api';
import { toText } from '@/shared/lib/text';
// Сессии чтения теории урока: активное время и глубина прокрутки (backend: /progress/theory-sessions).
import {
  API_BASE,
  apiFetch,
  readStoredSession,
  type RawApiRecord,
} from '@/shared/api';

export interface TheorySession {
  id: string;
  lessonId: string;
  userId: string;
  completedAt: string | null;
  activeTimeSeconds: number;
  maxScrollDepthPercent: number;
  createdAt: string;
  updatedAt: string;
}

export interface TheorySessionMetrics {
  completed_at: string;
  active_time_seconds: number;
  max_scroll_depth_percent: number;
}

export interface TheorySessionsFilters {
  createdFrom?: string;
  createdTo?: string;
  sort?: string;
}

type TheorySessionError = Error & {
  status?: number;
  payload?: unknown;
  userMessage?: string;
};

async function parseError(
  response: Response,
  fallbackMessage: string,
): Promise<TheorySessionError> {
  const contentType = response.headers.get('content-type') || '';
  const payload: unknown = contentType.includes('application/json')
    ? await response.json().catch(() => null)
    : await response.text().catch(() => '');
  const record = asRecord(payload);
  const detail = record.detail || asRecord(record.error).message || payload;
  const message =
    typeof detail === 'string' && detail.trim() ? detail : fallbackMessage;
  const error: TheorySessionError = new Error(message);
  error.status = response.status;
  error.payload = payload;
  error.userMessage = message;
  return error;
}

export async function createSession(
  lessonId: string,
  options: RequestInit = {},
): Promise<RawApiRecord> {
  const response = await apiFetch(
    `/progress/theory-sessions/${encodeURIComponent(lessonId)}`,
    {
      ...options,
      method: 'POST',
    },
    { clearOnUnauthorized: false },
  );

  if (!response.ok) {
    throw await parseError(response, 'Не удалось создать сессию теории.');
  }

  return asRecord(await response.json());
}

export async function updateSession(
  sessionId: string,
  metrics: TheorySessionMetrics,
  options: RequestInit = {},
): Promise<RawApiRecord> {
  const response = await apiFetch(
    `/progress/theory-sessions/${encodeURIComponent(sessionId)}`,
    {
      ...options,
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
        ...(options.headers || {}),
      },
      body: JSON.stringify({
        activeTimeSeconds: metrics.active_time_seconds,
        maxScrollDepthPercent: metrics.max_scroll_depth_percent,
        completedAt: metrics.completed_at,
      }),
    },
    { clearOnUnauthorized: false },
  );

  if (!response.ok) {
    throw await parseError(response, 'Не удалось сохранить метрики теории.');
  }

  return asRecord(await response.json());
}

function normalizeTheorySession(raw: RawApiRecord = {}): TheorySession {
  return {
    id: toText(raw.id || ''),
    lessonId: toText(raw.lesson_id || raw.lessonId || ''),
    userId: toText(raw.user_id || raw.userId || ''),
    completedAt: toText(raw.completed_at ?? raw.completedAt ?? null) || null,
    activeTimeSeconds:
      Number(raw.active_time_seconds ?? raw.activeTimeSeconds ?? 0) || 0,
    maxScrollDepthPercent:
      Number(raw.max_scroll_depth_percent ?? raw.maxScrollDepthPercent ?? 0) ||
      0,
    createdAt: toText(raw.created_at || raw.createdAt || ''),
    updatedAt: toText(raw.updated_at || raw.updatedAt || ''),
  };
}

function buildSessionsQuery(filters: TheorySessionsFilters = {}): string {
  const query = new URLSearchParams();
  if (filters.createdFrom) query.append('createdFrom', filters.createdFrom);
  if (filters.createdTo) query.append('createdTo', filters.createdTo);
  if (filters.sort) query.append('sort', filters.sort);
  return query.toString();
}

export async function getTheorySessions(
  lessonId: string,
  memberId: string,
  filters: TheorySessionsFilters = {},
  options: RequestInit = {},
): Promise<TheorySession[]> {
  if (!lessonId || !memberId) {
    throw new Error('Для загрузки метрик нужно выбрать урок и студента.');
  }

  const query = buildSessionsQuery(filters);
  const response = await apiFetch(
    `/progress/theory-sessions/${encodeURIComponent(lessonId)}/members/${encodeURIComponent(memberId)}${query ? `?${query}` : ''}`,
    {
      ...options,
      method: 'GET',
    },
    { clearOnUnauthorized: false },
  );

  if (!response.ok) {
    throw await parseError(response, 'Не удалось загрузить метрики теории.');
  }

  return asRecords(await response.json()).map(normalizeTheorySession);
}

/** Отправка метрик при закрытии страницы (fetch с keepalive). */
export function updateSessionKeepalive(
  sessionId: string,
  metrics: TheorySessionMetrics,
): boolean {
  const accessToken = readStoredSession().accessToken;

  if (!accessToken || !sessionId) {
    return false;
  }

  fetch(
    `${API_BASE}/progress/theory-sessions/${encodeURIComponent(sessionId)}`,
    {
      method: 'PATCH',
      keepalive: true,
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${accessToken}`,
      },
      body: JSON.stringify({
        activeTimeSeconds: metrics.active_time_seconds,
        maxScrollDepthPercent: metrics.max_scroll_depth_percent,
        completedAt: metrics.completed_at,
      }),
    },
  ).catch(() => {});

  return true;
}
