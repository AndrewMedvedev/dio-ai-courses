import { useEffect, useState } from 'react';
import { normalizePermissionCode } from './permissions';
import { usePermissionStore } from './permission-store';
import { usePersistenceScope } from './persistence-scope';
import { requestJson } from '@/shared/api';
import { isUuid } from '@/shared/lib/uuid';

export function useCourseAccess(
  courseVersionId?: string | null,
  revision = 0,
  local = false,
) {
  const scope = usePersistenceScope();
  const global = usePermissionStore((s) => s.permissions);
  const key =
    courseVersionId && isUuid(courseVersionId)
      ? [scope, courseVersionId, revision, global.join(',')].join('|')
      : '';
  const [resolved, setResolved] = useState<{
    key: string;
    grants: string[];
    failed?: boolean;
  }>();
  useEffect(() => {
    if (!key || !courseVersionId) return;
    const controller = new AbortController();
    void requestJson<unknown>(
      '/members/' + encodeURIComponent(courseVersionId) + '/permissions',
      { signal: controller.signal, cache: 'no-store' },
    )
      .then((data) => {
        if (!Array.isArray(data))
          throw new Error('Некорректный ответ о правах курса');
        if (!controller.signal.aborted)
          setResolved({ key, grants: data.map(normalizePermissionCode) });
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted)
          setResolved({
            key,
            grants: [],
            failed: Number((error as { status?: number })?.status) !== 403,
          });
      });
    return () => controller.abort();
  }, [courseVersionId, key]);
  const result = resolved?.key === key ? resolved : null;
  const can = (code: string) =>
    global.includes(code) && (local || !!result?.grants.includes(code));
  return {
    pending: !!key && !result,
    failed: result?.failed,
    canEdit: can('course:update'),
    canDelete: can('course:delete'),
    canInvite: can('course-invitations:invite'),
    canReview: can('assessment:review'),
    canReadReviews: can('assessment:read_review'),
  };
}
