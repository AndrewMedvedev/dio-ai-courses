import { asRecord } from '@/shared/api';
import { toText } from '@/shared/lib/text';
import { asRecords } from '@/shared/api';
// Запись на курс, ученики курса и курсы текущего ученика (backend: /members).
import {
  apiFetch,
  type CursorPage,
  type CursorPageParams,
  type PageParams,
  type RawApiRecord,
} from '@/shared/api';
import { mapCourseFromApi } from '../lib/mappers';
import type { CoursesPage } from '../model/types';

export interface CourseStudent {
  [key: string]: unknown;
  id: string;
  courseId: string;
  userId: string;
  role: string;
  createdAt: string;
  updatedAt: string;
  deletedAt: string | null;
}

export interface CourseStudentsPage {
  items: CourseStudent[];
  nextCursor: string | null;
  hasNext: boolean;
  size: number;
}

/** Ошибка запроса к /members с понятным сообщением. */
export interface MembersError extends Error {
  status?: number;
  payload?: unknown;
  userMessage?: string;
}

function normalizePaginatedCourses(
  data: RawApiRecord | null | undefined,
  { page = 1, size = 10 }: PageParams = {},
): CoursesPage {
  data = { ...data, ...asRecord(data?.meta) };
  const rawItems = Array.isArray(data)
    ? data
    : data?.items || data?.courses || data?.results || [];
  const items = asRecords(rawItems).map((item) => {
    const courseId = item.courseId ?? item.course_id;
    return mapCourseFromApi(
      courseId
        ? { ...item, id: courseId, versionId: item.versionId ?? item.id }
        : item,
    );
  });
  const total =
    Number(data?.total) || Number(data?.total_items) || items.length;
  const pages =
    Number(data?.pages) ||
    Number(data?.total_pages) ||
    Math.max(1, Math.ceil(total / Math.max(1, size)));

  return {
    ...data,
    items,
    page: Number(data?.page) || page,
    size: Number(data?.size) || size,
    total,
    pages,
    total_pages: pages,
    has_next: Boolean(data?.has_next ?? data?.hasNext ?? page < pages),
    has_prev: Boolean(data?.has_prev ?? data?.hasPrev ?? page > 1),
  };
}

async function parseError(
  response: Response,
  fallbackMessage: string,
): Promise<MembersError> {
  const contentType = response.headers.get('content-type') || '';
  const payload: unknown = contentType.includes('application/json')
    ? await response.json().catch(() => null)
    : await response.text().catch(() => '');
  const record = asRecord(payload);
  const detail = record.detail || asRecord(record.error).message || payload;
  const message =
    typeof detail === 'string' && detail.trim() ? detail : fallbackMessage;
  const error: MembersError = new Error(message);
  error.status = response.status;
  error.payload = payload;
  error.userMessage = message;
  return error;
}

export async function signCourse(
  courseId: string,
  options: RequestInit = {},
): Promise<RawApiRecord> {
  const response = await apiFetch(
    `/members/${encodeURIComponent(courseId)}/enroll`,
    {
      ...options,
      method: 'POST',
    },
  );

  if (!response.ok) {
    throw await parseError(response, 'Не удалось записаться на курс.');
  }

  return asRecord(await response.json());
}

function normalizeStudent(raw: RawApiRecord = {}): CourseStudent {
  return {
    id: toText(raw.id || ''),
    courseId: toText(raw.course_id || raw.courseId || ''),
    userId: toText(raw.user_id || raw.userId || ''),
    role: toText(raw.role || ''),
    createdAt: toText(raw.created_at || raw.createdAt || ''),
    updatedAt: toText(raw.updated_at || raw.updatedAt || ''),
    deletedAt: toText(raw.deleted_at ?? raw.deletedAt ?? null) || null,
  };
}

export function normalizeCourseStudentsPage(
  data: CursorPage<RawApiRecord> | RawApiRecord,
  requestedSize: number,
): CourseStudentsPage {
  const meta = asRecord(data.meta);
  return {
    items: asRecords(data.items).map(normalizeStudent),
    nextCursor: typeof meta.next_cursor === 'string' ? meta.next_cursor : null,
    hasNext: meta.has_next === true,
    size: Number(meta.size) || requestedSize,
  };
}

export async function fetchCourseMembersPage(
  courseId: string,
  { cursor, size = 20 }: CursorPageParams = {},
  options: RequestInit = {},
): Promise<CourseStudentsPage> {
  const query = `size=${size}${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ''}`;
  const response = await apiFetch(
    `/members/${encodeURIComponent(courseId)}?${query}`,
    { ...options, method: 'GET' },
  );
  if (!response.ok) {
    throw await parseError(response, 'Не удалось загрузить студентов курса.');
  }
  return normalizeCourseStudentsPage(asRecord(await response.json()), size);
}

export const getCourseStudents = fetchCourseMembersPage;

export async function getMyCourses(
  { page = 1, size = 10 }: PageParams = {},
  options: RequestInit = {},
): Promise<CoursesPage> {
  const query = new URLSearchParams({ page: String(page), size: String(size) });
  const response = await apiFetch(`/members?${query.toString()}`, {
    ...options,
    method: 'GET',
  });

  if (!response.ok) {
    throw await parseError(response, 'Не удалось загрузить ваши курсы.');
  }

  const data = asRecord(await response.json());
  return normalizePaginatedCourses(data, { page, size });
}
