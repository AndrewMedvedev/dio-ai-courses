import { asRecord } from '@/shared/api';
import { toText } from '@/shared/lib/text';
import {
  apiFetch,
  requestJson,
  type ApiError,
  type RawApiRecord,
} from '@/shared/api';
import type {
  User,
  UserProfile,
  UserSearchFilters,
  UserSearchPage,
} from '../model/types';

// Точечный поиск по уникальному email (индекс в БД): null, если такого пользователя нет.
export async function findUserByEmail(
  email: string,
  options: RequestInit = {},
): Promise<User | null> {
  try {
    return await requestJson(
      `/users/by-email/${encodeURIComponent(email)}`,
      options,
    );
  } catch (error) {
    if ((error as ApiError | null)?.status === 404) return null;
    throw error;
  }
}

export async function searchUsers(
  filters: UserSearchFilters,
  options: { signal?: AbortSignal } = {},
): Promise<UserSearchPage> {
  const query = new URLSearchParams();
  if (filters.email?.trim()) query.set('email', filters.email.trim());
  if (filters.username?.trim()) query.set('username', filters.username.trim());
  if (filters.fullName?.trim()) query.set('full_name', filters.fullName.trim());
  query.set('page', String(filters.page ?? 1));
  query.set('size', String(filters.size ?? 10));
  if (
    !filters.email?.trim() &&
    !filters.username?.trim() &&
    !filters.fullName?.trim()
  ) {
    throw new Error('Укажите критерий поиска пользователя.');
  }
  const response = await apiFetch(`/users/search?${query.toString()}`, {
    ...options,
    method: 'POST',
  });
  if (!response.ok) {
    throw await parseError(response, 'Не удалось найти пользователей.');
  }
  const data = asRecord(await response.json());
  const items = Array.isArray(data.items)
    ? data.items.map((item) => normalizeUser(asRecord(item)))
    : [];
  const page = Number(data.page) || filters.page || 1;
  const size = Number(data.size) || filters.size || 10;
  const total = Number(data.total ?? data.total_items ?? items.length);
  const totalPages =
    Number(data.total_pages ?? data.pages) ||
    Math.max(1, Math.ceil(total / size));
  return {
    items,
    page,
    size,
    total,
    total_pages: totalPages,
    has_next: Boolean(data.has_next ?? page < totalPages),
    has_prev: Boolean(data.has_prev ?? page > 1),
  };
}

export async function fetchUserById(userId: string): Promise<User> {
  return requestJson(`/users/${encodeURIComponent(userId)}`);
}

async function parseError(
  response: Response,
  fallbackMessage: string,
): Promise<
  Error & { status?: number; payload?: unknown; userMessage?: string }
> {
  const contentType = response.headers.get('content-type') || '';
  const payload: unknown = contentType.includes('application/json')
    ? await response.json().catch(() => null)
    : await response.text().catch(() => '');
  const record = asRecord(payload);
  const detail = record.detail || asRecord(record.error).message || payload;
  const message =
    typeof detail === 'string' && detail.trim() ? detail : fallbackMessage;
  const error: Error & {
    status?: number;
    payload?: unknown;
    userMessage?: string;
  } = new Error(message);
  error.status = response.status;
  error.payload = payload;
  error.userMessage = message;
  return error;
}

function normalizeUser(raw: RawApiRecord = {}): UserProfile {
  return {
    id: toText(raw.id || raw.user_id || raw.userId || ''),
    fullName: toText(raw.fullName || raw.full_name || ''),
    avatarUrl: toText(raw.avatarUrl || raw.avatar_url || ''),
    email: toText(raw.email || ''),
    username: toText(raw.username || ''),
    isActive: Boolean(raw.isActive ?? raw.is_active ?? true),
    createdAt: toText(raw.createdAt || raw.created_at || ''),
    updatedAt: toText(raw.updatedAt || raw.updated_at || ''),
  };
}

/** Профиль пользователя в формате интерфейса (camelCase). */
export async function getUserById(
  userId: string,
  options: RequestInit = {},
): Promise<UserProfile> {
  const response = await apiFetch(`/users/${encodeURIComponent(userId)}`, {
    ...options,
    method: 'GET',
  });

  if (!response.ok) {
    throw await parseError(
      response,
      'Не удалось загрузить данные пользователя.',
    );
  }

  return normalizeUser(asRecord(await response.json()));
}
