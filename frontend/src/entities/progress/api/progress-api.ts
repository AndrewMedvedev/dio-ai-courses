import { asRecord, asRecords } from '@/shared/api';
// Прогресс прохождения курса (backend: /progress/*).
import {
  requestJson,
  type CursorPageParams,
  type RawApiRecord,
} from '@/shared/api';

// Прогресс всех учеников курса — для автора и преподавателей (страница метрик).
export async function fetchCourseStudentsProgress(
  courseId: string,
  { cursor, size = 100 }: CursorPageParams = {},
  options: RequestInit = {},
): Promise<{
  items: RawApiRecord[];
  nextCursor: string | null;
  hasNext: boolean;
  size: number;
}> {
  const query = `size=${size}${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ''}`;
  const data = await requestJson(
    `/progress/courses/${encodeURIComponent(courseId)}/members?${query}`,
    options,
  );
  const meta = asRecord(data?.meta);
  return {
    items: asRecords(data?.items),
    nextCursor: typeof meta.next_cursor === 'string' ? meta.next_cursor : null,
    hasNext: meta.has_next === true,
    size: Number(meta.size) || size,
  };
}

// Прогресс прохождения курса текущим учеником (backend: /progress/*).
export async function fetchCourseProgress(
  courseId: string,
  options: RequestInit = {},
): Promise<RawApiRecord | null> {
  return requestJson(
    `/progress/courses/${encodeURIComponent(courseId)}`,
    options,
  );
}

export async function createCourseProgress(
  courseId: string,
): Promise<RawApiRecord | null> {
  return requestJson(`/progress/courses/${encodeURIComponent(courseId)}`, {
    method: 'POST',
  });
}

export async function recalculateCourseProgress(
  courseId: string,
): Promise<RawApiRecord | null> {
  return requestJson(`/progress/courses/${encodeURIComponent(courseId)}`, {
    method: 'PATCH',
  });
}

export async function fetchModuleProgress(
  moduleId: string,
  options: RequestInit = {},
): Promise<RawApiRecord | null> {
  return requestJson(
    `/progress/modules/${encodeURIComponent(moduleId)}`,
    options,
  );
}

export async function createModuleProgress(
  courseId: string,
  moduleId: string,
): Promise<RawApiRecord | null> {
  return requestJson(
    `/progress/courses/${encodeURIComponent(courseId)}/modules/${encodeURIComponent(moduleId)}`,
    { method: 'POST' },
  );
}

export async function fetchLessonProgress(
  lessonId: string,
  options: RequestInit = {},
): Promise<RawApiRecord | null> {
  return requestJson(
    `/progress/lessons/${encodeURIComponent(lessonId)}`,
    options,
  );
}

export async function createLessonProgress(
  moduleId: string,
  lessonId: string,
): Promise<RawApiRecord | null> {
  return requestJson(
    `/progress/module/${encodeURIComponent(moduleId)}/lessons/${encodeURIComponent(lessonId)}`,
    { method: 'POST' },
  );
}

export async function completeLessonTheory(
  lessonId: string,
): Promise<RawApiRecord | null> {
  return requestJson(`/progress/lessons/${encodeURIComponent(lessonId)}`, {
    method: 'PATCH',
  });
}
