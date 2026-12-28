import { COURSE_SETTINGS_FIELDS } from '../model/course-settings';
import { toText } from '@/shared/lib/text';
import {
  asRecords,
  requestJson,
  jsonRequest,
  type RawApiRecord,
} from '@/shared/api';

export async function latestVersion(
  courseId: string,
  options: RequestInit = {},
) {
  const page = await requestJson(
    '/versions/courses/' + encodeURIComponent(courseId),
    options,
  );
  const version = asRecords(page.items ?? page)[0];
  if (!version?.id) throw new Error('Версия курса не найдена.');
  return version;
}
export async function versionId(courseId: string) {
  return toText((await latestVersion(courseId)).id);
}
export interface CourseVersionResponse {
  id: string;
  courseId: string;
  version: number;
  title: string;
  description: string;
  difficulty: string;
  tags: string[];
  imageId: string | null;
  learningObjectives: string[];
  courseSettings: Record<string, unknown>;
  assignmentSettings: Record<string, unknown>;
  status: string;
  changelog: string | null;
}

export function getCourseVersion(
  id: string,
  options: RequestInit = {},
): Promise<CourseVersionResponse> {
  return requestJson<CourseVersionResponse>(
    '/versions/' + encodeURIComponent(id),
    { cache: 'no-store', ...options },
  );
}

export function readBasicVersion(id: string, options: RequestInit = {}) {
  return requestJson(
    '/versions/' + encodeURIComponent(id) + '/basic-info',
    options,
  );
}
export function createCourseDraft(
  courseId: string,
  sourceVersionId: string,
  copyAssessments = true,
  changelog = '',
) {
  return jsonRequest(
    '/versions/courses/' + encodeURIComponent(courseId),
    'POST',
    { sourceVersionId, copyAssessments, ...(changelog ? { changelog } : {}) },
  );
}
export async function saveSettings(
  courseId: string,
  version: string,
  data: RawApiRecord,
) {
  const settings = { ...((data.courseSettings ?? {}) as RawApiRecord) };
  const visibility = settings.visibility ?? data.visibility;
  delete settings.visibility;
  if (Object.keys(settings).length)
    await jsonRequest(
      '/versions/' + encodeURIComponent(version) + '/settings',
      'PATCH',
      settings,
    );
  if (data.assignmentSettings)
    await jsonRequest(
      '/versions/' + encodeURIComponent(version) + '/assignment-settings',
      'PATCH',
      data.assignmentSettings,
    );
  if (visibility || data.enrollmentMode)
    await jsonRequest(
      '/courses/' + encodeURIComponent(courseId) + '/settings',
      'PATCH',
      { visibility, enrollmentMode: data.enrollmentMode },
    );
}

export async function listCourseVersions(id: string, signal: AbortSignal) {
  const rows: CourseVersionResponse[] = [];
  for (let page = 1; ; page++) {
    const data = await requestJson<{
      items: CourseVersionResponse[];
      meta?: { pages?: number; has_next?: boolean; hasNext?: boolean };
    }>(
      '/versions/courses/' +
        encodeURIComponent(id) +
        '?page=' +
        page +
        '&size=50',
      { signal, cache: 'no-store' },
    );
    if (!data.items.length || rows.some((item) => item.id === data.items[0].id))
      break;
    rows.push(...data.items);
    if (!(
      data.meta?.has_next ??
      data.meta?.hasNext ??
      page < (data.meta?.pages ?? page)
    ))
      break;
  }
  return rows;
}

export interface ProgramSnapshot {
  fields: [string, string][];
  modules: string[];
}
export async function getProgramSnapshot(
  id: string,
  signal: AbortSignal,
): Promise<ProgramSnapshot> {
  const v = await readBasicVersion(id, { signal, cache: 'no-store' });
  const settings = {
    ...((v.courseSettings ?? {}) as RawApiRecord),
    ...((v.assignmentSettings ?? {}) as RawApiRecord),
  };
  const fields: [string, string][] = [
    ['Название', toText(v.title)],
    ['Описание', toText(v.description) || '—'],
    ['Темы', Array.isArray(v.tags) ? v.tags.join(', ') || '—' : '—'],
  ];
  for (const [key, [label, values]] of Object.entries(COURSE_SETTINGS_FIELDS)) {
    if (key === 'visibility') continue;
    const value = toText(settings[key]);
    const labels: Record<string, string> = values;
    fields.push([
      label,
      Object.hasOwn(labels, value) ? labels[value] : value || '—',
    ]);
  }
  return {
    fields,
    modules: asRecords(v.modules).map((m) => toText(m.title) || 'Без названия'),
  };
}
