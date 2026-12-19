import { asRecord } from '@/shared/api';
import { toText } from '@/shared/lib/text';
import {
  completeLessonTheory,
  createCourseProgress,
  createLessonProgress,
  createModuleProgress,
  fetchCourseProgress,
  fetchLessonProgress,
  fetchModuleProgress,
  recalculateCourseProgress,
} from '../api/progress-api';
import type { RawApiRecord } from '@/shared/api';

// Статусы прохождения урока/модуля для отрисовки цветами.
export const PROGRESS_STATUS = {
  NOT_STARTED: 'not_started',
  IN_PROGRESS: 'in_progress',
  COMPLETED: 'completed',
} as const;

export type ProgressStatus =
  (typeof PROGRESS_STATUS)[keyof typeof PROGRESS_STATUS];

export interface CourseProgress {
  id: string;
  courseId: string;
  userId: string;
  /** 0–100 */
  percent: number;
}

export function requiredParts(course: { [key: string]: unknown } | null) {
  const settings = asRecord(
    course?.assignmentSettings ?? course?.assignment_settings,
  );
  return {
    practice: (settings.practiceEnabled ?? settings.practice_enabled) !== false,
    test: (settings.testsEnabled ?? settings.tests_enabled) !== false,
  };
}
export interface LessonProgress {
  requiredParts?: ReturnType<typeof requiredParts>;
  id: string;
  lessonId: string;
  moduleProgressId: string;
  updatedAt?: string | null;
  theoryCompletedAt: string | null;
  practiceCompletedAt: string | null;
  testCompletedAt: string | null;
}

export interface ModuleProgressSummary {
  total: number;
  completed: number;
  started: number;
  status: ProgressStatus;
}

/** Модуль с уроками — достаточно id уроков. */
interface BlockWithLessons {
  lessons?: Array<{ id: string }>;
}

export const PROGRESS_STATUS_LABELS: Record<ProgressStatus, string> = {
  [PROGRESS_STATUS.NOT_STARTED]: 'Не начат',
  [PROGRESS_STATUS.IN_PROGRESS]: 'В процессе',
  [PROGRESS_STATUS.COMPLETED]: 'Пройден',
};

const LESSON_PROGRESS_CONCURRENCY = 4;
const pendingRequests = new Map<string, Promise<unknown>>();

function isStatus(error: unknown, status: number): boolean {
  return Number((error as { status?: unknown } | null)?.status) === status;
}

// Один и тот же запрос (например, создание прогресса урока) не отправляем дважды,
// пока первый ещё в полёте: эффекты React в StrictMode вызываются повторно.
function once<T>(key: string, factory: () => Promise<T>): Promise<T> {
  if (pendingRequests.has(key)) {
    return pendingRequests.get(key) as Promise<T>;
  }
  const promise = factory().finally(() => pendingRequests.delete(key));
  pendingRequests.set(key, promise);
  return promise;
}

export function normalizeCourseProgress(
  raw: RawApiRecord | null | undefined,
): CourseProgress | null {
  if (!raw || typeof raw !== 'object') return null;
  const percent = Number(raw.progress_percent ?? raw.progressPercent ?? 0);
  return {
    id: toText(raw.id || ''),
    courseId: toText(raw.course_id || raw.courseId || ''),
    userId: toText(raw.user_id || raw.userId || ''),
    percent: Number.isFinite(percent) ? Math.min(100, Math.max(0, percent)) : 0,
  };
}

export function normalizeLessonProgress(
  raw: RawApiRecord | null | undefined,
): LessonProgress | null {
  if (!raw || typeof raw !== 'object') return null;
  return {
    id: toText(raw.id || ''),
    lessonId: toText(raw.lesson_id || raw.lessonId || ''),
    moduleProgressId: toText(
      raw.module_progress_id || raw.moduleProgressId || '',
    ),
    updatedAt: toText(raw.updated_at ?? raw.updatedAt) || null,
    theoryCompletedAt:
      toText(raw.theory_completed_at ?? raw.theoryCompletedAt ?? null) || null,
    practiceCompletedAt:
      toText(raw.practice_completed_at ?? raw.practiceCompletedAt ?? null) ||
      null,
    testCompletedAt:
      toText(raw.test_completed_at ?? raw.testCompletedAt ?? null) || null,
  };
}

// Учитываем только типы заданий, включённые в закреплённой версии.
export function getLessonProgressStatus(
  progress: LessonProgress | null | undefined,
): ProgressStatus {
  if (!progress) return PROGRESS_STATUS.NOT_STARTED;
  const parts = [
    progress.theoryCompletedAt,
    ...(progress.requiredParts?.practice === false
      ? []
      : [progress.practiceCompletedAt]),
    ...(progress.requiredParts?.test === false
      ? []
      : [progress.testCompletedAt]),
  ];
  const done = parts.filter(Boolean).length;
  if (done === parts.length) return PROGRESS_STATUS.COMPLETED;
  return done > 0 ? PROGRESS_STATUS.IN_PROGRESS : PROGRESS_STATUS.NOT_STARTED;
}

export function getModuleProgressSummary(
  block: BlockWithLessons | null | undefined,
  lessonProgressById: Record<string, LessonProgress | null> = {},
): ModuleProgressSummary {
  const lessons = block?.lessons || [];
  let completed = 0;
  let started = 0;
  lessons.forEach((lesson) => {
    const status = getLessonProgressStatus(lessonProgressById[lesson.id]);
    if (status === PROGRESS_STATUS.COMPLETED) completed += 1;
    if (status !== PROGRESS_STATUS.NOT_STARTED) started += 1;
  });

  let status: ProgressStatus = PROGRESS_STATUS.NOT_STARTED;
  if (lessons.length > 0 && completed === lessons.length) {
    status = PROGRESS_STATUS.COMPLETED;
  } else if (started > 0) {
    status = PROGRESS_STATUS.IN_PROGRESS;
  }

  return { total: lessons.length, completed, started, status };
}

export async function getCourseProgress(
  courseId: string,
): Promise<CourseProgress | null> {
  try {
    return normalizeCourseProgress(await fetchCourseProgress(courseId));
  } catch (error) {
    if (isStatus(error, 404)) return null;
    throw error;
  }
}

export async function getLessonProgress(
  lessonId: string,
): Promise<LessonProgress | null> {
  try {
    return normalizeLessonProgress(await fetchLessonProgress(lessonId));
  } catch (error) {
    if (isStatus(error, 404)) return null;
    throw error;
  }
}

// GET → при 404 POST → при 409 (запись создалась параллельно) снова GET.
async function ensureRecord({
  read,
  create,
}: {
  read: () => Promise<RawApiRecord | null>;
  create: () => Promise<RawApiRecord | null>;
}): Promise<RawApiRecord | null> {
  try {
    return await read();
  } catch (error) {
    if (!isStatus(error, 404)) throw error;
  }
  try {
    return await create();
  } catch (error) {
    if (isStatus(error, 409)) return read();
    throw error;
  }
}

export function ensureCourseProgress(
  courseId: string,
): Promise<CourseProgress | null> {
  return once(`course:${courseId}`, async () =>
    normalizeCourseProgress(
      await ensureRecord({
        read: () => fetchCourseProgress(courseId),
        create: () => createCourseProgress(courseId),
      }),
    ),
  );
}

export function ensureModuleProgress(
  courseId: string,
  moduleId: string,
): Promise<RawApiRecord | null> {
  return once(`module:${moduleId}`, async () => {
    await ensureCourseProgress(courseId);
    return ensureRecord({
      read: () => fetchModuleProgress(moduleId),
      create: () => createModuleProgress(courseId, moduleId),
    });
  });
}

export function ensureLessonProgress(
  courseId: string,
  moduleId: string,
  lessonId: string,
): Promise<LessonProgress | null> {
  return once(`lesson:${lessonId}`, async () => {
    await ensureModuleProgress(courseId, moduleId);
    return normalizeLessonProgress(
      await ensureRecord({
        read: () => fetchLessonProgress(lessonId),
        create: () => createLessonProgress(moduleId, lessonId),
      }),
    );
  });
}

export async function markLessonTheoryCompleted(
  lessonId: string,
): Promise<LessonProgress | null> {
  return normalizeLessonProgress(await completeLessonTheory(lessonId));
}

export async function syncCourseProgressPercent(
  courseId: string,
): Promise<CourseProgress | null> {
  return normalizeCourseProgress(await recalculateCourseProgress(courseId));
}

// Отдельной ручки «весь прогресс курса» на backend нет, поэтому прогресс уроков
// для дерева запрашиваем по одному с ограничением параллельности.
export async function getLessonsProgress(
  lessonIds: Array<string | null | undefined> | null | undefined,
  { signal }: { signal?: AbortSignal } = {},
): Promise<Record<string, LessonProgress | null>> {
  const ids = [
    ...new Set((lessonIds || []).filter((id): id is string => Boolean(id))),
  ];
  const result: Record<string, LessonProgress | null> = {};
  let cursor = 0;

  async function worker(): Promise<void> {
    while (cursor < ids.length) {
      if (signal?.aborted) return;
      const lessonId = ids[cursor];
      cursor += 1;
      try {
        result[lessonId] = await getLessonProgress(lessonId);
      } catch {
        result[lessonId] = null;
      }
    }
  }

  await Promise.all(
    Array.from(
      { length: Math.min(LESSON_PROGRESS_CONCURRENCY, ids.length) },
      worker,
    ),
  );
  return result;
}
