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
export function readBasicVersion(id: string, options: RequestInit = {}) {
  return requestJson(
    '/versions/' + encodeURIComponent(id) + '/basic-info',
    options,
  );
}
export function createCourseDraft(courseId: string, sourceVersionId: string) {
  return jsonRequest(
    '/versions/courses/' + encodeURIComponent(courseId),
    'POST',
    { sourceVersionId, copyAssessments: true },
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
